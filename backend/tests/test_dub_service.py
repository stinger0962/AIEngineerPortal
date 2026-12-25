import pytest


def test_probe_duration_rejects_too_long(monkeypatch):
    import app.services.dub_service as dub

    class FakeYDL:
        def __init__(self, opts): ...
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def extract_info(self, url, download): return {"duration": 1300}

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    with pytest.raises(ValueError, match="20 分钟"):
        dub.probe_duration("https://youtu.be/abc12345678")


def test_probe_duration_returns_seconds(monkeypatch):
    import app.services.dub_service as dub

    class FakeYDL:
        def __init__(self, opts): ...
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def extract_info(self, url, download): return {"duration": 300}

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    assert dub.probe_duration("https://youtu.be/abc12345678") == 300


def test_extract_segments_uses_translation_task(monkeypatch, tmp_path):
    """ASR must use Whisper's translation task (any language -> English), which is
    robust to mixed / mis-detected source audio — NOT transcription, which locked onto
    Korean on a mainly-English video and produced a Korean transcript."""
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import openai

    def fake_extract(video_path, out_path, sr, ch):
        from pathlib import Path
        Path(out_path).write_bytes(b"x")
        return out_path

    resp = MagicMock()
    resp.segments = [{"start": 0.0, "end": 1.0, "text": "Hello world"}]
    client = MagicMock()
    client.audio.translations.create.return_value = resp

    monkeypatch.setattr(dub, "_extract_audio", fake_extract)
    monkeypatch.setattr(openai, "OpenAI", lambda api_key: client)

    out = dub.extract_segments("video.mp4", "k")
    assert out == [{"start": 0.0, "end": 1.0, "text": "Hello world"}]
    assert client.audio.translations.create.called
    assert not client.audio.transcriptions.create.called


def test_translate_segments_parses_numbered(monkeypatch):
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import anthropic

    segs = [{"start": 0, "end": 1, "text": "Hello"}, {"start": 1, "end": 2, "text": "World"}]
    msg = MagicMock(); msg.content = [MagicMock(text="1. 你好\n2. 世界")]
    client = MagicMock(); client.messages.create.return_value = msg
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)

    out = dub.translate_segments(segs, "k", "m")
    assert out == ["你好", "世界"]


def test_translate_segments_missing_line_is_blank_not_source(monkeypatch):
    """A missing translated line must NOT fall back to the foreign source text
    (that dubbed videos in their original language) — it becomes "" (silence)."""
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import anthropic

    segs = [{"start": 0, "end": 1, "text": "Hello"}, {"start": 1, "end": 2, "text": "World"}]
    first = MagicMock(); first.content = [MagicMock(text="1. 你好")]  # line 2 missing
    second = MagicMock(); second.content = [MagicMock(text="抱歉")]    # …and again when retried
    client = MagicMock(); client.messages.create.side_effect = [first, second]
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)

    out = dub.translate_segments(segs, "k", "m")
    assert out == ["你好", ""]


def test_translate_segments_skips_untranslated_hangul(monkeypatch):
    """If a 'translation' is still in the source language (Hangul/kana), drop it —
    never synthesize the foreign text as the Chinese dub."""
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import anthropic

    segs = [{"start": 0, "end": 1, "text": "안녕하세요"}, {"start": 1, "end": 2, "text": "감사"}]
    msg = MagicMock(); msg.content = [MagicMock(text="1. 안녕하세요\n2. 你好")]  # line 1 not translated
    client = MagicMock(); client.messages.create.return_value = msg
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)

    out = dub.translate_segments(segs, "k", "m")
    assert out == ["", "你好"]


def _claude(monkeypatch, *replies):
    from unittest.mock import MagicMock
    import anthropic

    client = MagicMock()
    client.messages.create.side_effect = [MagicMock(content=[MagicMock(text=r)]) for r in replies]
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)
    return client


def test_translate_segments_retries_a_line_left_in_english(monkeypatch):
    """English handed back untranslated used to count as success and was read aloud."""
    import app.services.dub_service as dub

    segs = [{"start": 0, "end": 5, "text": "Open the settings panel first."},
            {"start": 5, "end": 10, "text": "Then pick a model."}]
    client = _claude(monkeypatch, "1. Open the settings panel first.\n2. 然后选一个模型。", "1. 先打开设置面板。")
    assert dub.translate_segments(segs, "k", "m") == ["先打开设置面板。", "然后选一个模型。"]
    assert client.messages.create.call_count == 2


def test_translate_segments_keeps_short_product_names(monkeypatch):
    import app.services.dub_service as dub

    segs = [{"start": 0, "end": 2, "text": "Antigravity 2.0"}]
    _claude(monkeypatch, "1. [10字] Antigravity 2.0")  # an echoed length hint is not read aloud
    assert dub.translate_segments(segs, "k", "m") == ["Antigravity 2.0"]


def test_translate_segments_stops_before_paying_for_voice_when_many_lines_are_missing(monkeypatch):
    import app.services.dub_service as dub

    segs = [{"start": i, "end": i + 1, "text": f"this is line number {i}"} for i in range(10)]
    seven = "\n".join(f"{n}. 第{n}句" for n in range(1, 8))
    _claude(monkeypatch, seven, "抱歉")
    with pytest.raises(ValueError, match="10 句里有 3 句"):
        dub.translate_segments(segs, "k", "m")


def test_translate_segments_keeps_finished_batches(monkeypatch, tmp_path):
    import app.services.dub_service as dub

    segs = [{"start": i, "end": i + 1, "text": f"this is line number {i}"} for i in range(40)]
    first = "\n".join(f"{n}. 第{n}句" for n in range(1, 31))
    _claude(monkeypatch, first)  # the second batch finds no reply and blows up
    with pytest.raises(StopIteration):
        dub.translate_segments(segs, "k", "m", partial=tmp_path / "zh.partial")
    client = _claude(monkeypatch, "\n".join(f"{n}. 后{n}句" for n in range(1, 11)))
    out = dub.translate_segments(segs, "k", "m", partial=tmp_path / "zh.partial")
    assert (out[0], out[30], client.messages.create.call_count) == ("第1句", "后1句", 1)


def test_translate_segments_batches_long_input(monkeypatch):
    """Long videos are translated in batches so the response never truncates
    (the truncation that caused the source-language fallback)."""
    import re as _re
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import anthropic

    segs = [{"start": i, "end": i + 1, "text": f"line{i}"} for i in range(70)]

    def fake_create(model, max_tokens, messages):
        nums = _re.findall(r"(?m)^(\d+)\.", messages[0]["content"])
        msg = MagicMock(); msg.content = [MagicMock(text="\n".join(f"{n}. 中{n}" for n in nums))]
        return msg

    client = MagicMock(); client.messages.create.side_effect = fake_create
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)

    out = dub.translate_segments(segs, "k", "m")
    assert len(out) == 70
    assert all(t for t in out)  # every segment translated, none blank
    assert client.messages.create.call_count == 3  # ceil(70 / 30)


def test_translate_segments_raises_when_mostly_untranslated(monkeypatch):
    """A wholesale translation failure raises (clear error) instead of shipping a
    silent/foreign dub."""
    import pytest
    import app.services.dub_service as dub
    from unittest.mock import MagicMock
    import anthropic

    segs = [{"start": i, "end": i + 1, "text": f"line{i}"} for i in range(6)]
    msg = MagicMock(); msg.content = [MagicMock(text="sorry, no.")]  # nothing parseable
    client = MagicMock(); client.messages.create.return_value = msg
    monkeypatch.setattr(anthropic, "Anthropic", lambda api_key: client)

    with pytest.raises(ValueError, match="翻译失败"):
        dub.translate_segments(segs, "k", "m")


def test_merge_sentences_groups_fragments():
    from app.services.dub_service import merge_sentences
    segs = [
        {"start": 0.0, "end": 1.0, "text": "We will win"},
        {"start": 1.0, "end": 2.0, "text": "if"},
        {"start": 4.0, "end": 5.0, "text": "we try hard."},
        {"start": 5.0, "end": 6.0, "text": "Next sentence!"},
    ]
    merged = merge_sentences(segs)
    assert len(merged) == 2
    assert merged[0]["text"] == "We will win if we try hard."
    assert merged[0]["start"] == 0.0 and merged[0]["end"] == 5.0  # spans first..last fragment
    assert merged[1]["text"] == "Next sentence!"


def test_merge_sentences_force_splits_long_runon():
    from app.services.dub_service import merge_sentences
    # no terminal punctuation, but exceeds the char cap → must still split, never one giant clip
    segs = [{"start": float(i), "end": float(i + 1), "text": "很长的没有标点的句子片段"} for i in range(40)]
    merged = merge_sentences(segs)
    assert len(merged) >= 2


def test_merge_sentences_empty_safe():
    from app.services.dub_service import merge_sentences
    assert merge_sentences([]) == []


def test_plan_placements_anchors_caps_and_overflows():
    from app.services.dub_service import plan_placements, _MAX_ATEMPO
    # video_ms=8000; segs end at 6s, video ends at 8s
    # seg0: start=0,end=2 → next_start=2000, clip=1500 → fits (ratio 1.0, dur=1500)
    # seg1: start=2,end=4 → next_start=4000, cursor=1500, pos=2000, avail=2000, clip=5000 → ratio=min(2.5,1.15)=1.15
    # seg2: start=4,end=6 → next_start=video_ms=8000, cursor=2000+int(5000/1.15)=2000+4348=6348, pos=6348, avail=1652, clip=1000 → fits
    segs = [{"start": 0, "end": 2}, {"start": 2, "end": 4}, {"start": 4, "end": 6}]
    plans = plan_placements(segs, [1500, 5000, 1000], video_ms=8000)

    assert plans[0]["pos"] == 0 and plans[0]["ratio"] == 1.0 and plans[0]["dur"] == 1500
    assert plans[1]["ratio"] == _MAX_ATEMPO
    assert plans[1]["pos"] == 2000
    assert plans[1]["dur"] == 4348  # int(round(5000 / 1.15))
    assert plans[2]["pos"] == 6348  # cursor pushed forward by capped seg1 (anti-overlap)


def test_probe_local_duration_rejects_too_long(monkeypatch):
    import app.services.dub_service as dub

    class R:
        stdout = "1300.0"

    monkeypatch.setattr(dub.subprocess, "run", lambda *a, **k: R())
    with pytest.raises(ValueError, match="20 分钟"):
        dub.probe_local_duration("/tmp/x.mp4")


def test_probe_local_duration_returns_seconds(monkeypatch):
    import app.services.dub_service as dub

    class R:
        stdout = "300.5\n"

    monkeypatch.setattr(dub.subprocess, "run", lambda *a, **k: R())
    assert dub.probe_local_duration("/tmp/x.mp4") == 300


def test_probe_local_duration_rejects_non_video(monkeypatch):
    import app.services.dub_service as dub

    def boom(*a, **k):
        raise RuntimeError("not a video")

    monkeypatch.setattr(dub.subprocess, "run", boom)
    with pytest.raises(ValueError, match="无法识别为视频"):
        dub.probe_local_duration("/tmp/notvideo.txt")


from app.services.dub_service import plan_placements, estimate_ms, compute_base_speed


def test_tts_bytes_passes_speed(monkeypatch):
    import app.services.podcast_service as ps
    captured = {}
    class _Resp:
        def raise_for_status(self): pass
        def json(self): return {"base_resp": {"status_code": 0}, "data": {"audio": "00"}}
    def fake_post(url, headers=None, json=None, timeout=None):
        captured["speed"] = json["voice_setting"]["speed"]
        return _Resp()
    import httpx
    monkeypatch.setattr(httpx, "post", fake_post)
    ps._tts_bytes("你好", "v", "k", "g", "m", "https://api.minimax.io", speed=1.2)
    assert captured["speed"] == 1.2


def test_estimate_ms_proportional():
    assert estimate_ms("") == 0
    a, b = estimate_ms("六个字六个"), estimate_ms("十二个字十二个字十二")
    assert b > a > 0


def test_compute_base_speed_fits_when_roomy():
    assert compute_base_speed(["你好"], 60_000) == 1.0


def test_compute_base_speed_speeds_up_when_dense():
    zh = ["这是一段很长很长的中文" * 20]
    g = compute_base_speed(zh, 3_000)
    assert 1.0 < g <= 1.30


def test_plan_placements_uses_following_gap():
    segs = [{"start": 0.0, "end": 1.0}, {"start": 5.0, "end": 6.0}]
    plans = plan_placements(segs, [2000, 500], video_ms=8000)
    assert plans[0]["ratio"] == 1.0 and plans[0]["pos"] == 0
    assert plans[0]["dur"] == 2000


def test_plan_placements_speeds_when_exceeds_gap():
    segs = [{"start": 0.0, "end": 1.0}, {"start": 5.0, "end": 6.0}]
    plans = plan_placements(segs, [6000, 500], video_ms=8000)
    assert 1.0 < plans[0]["ratio"] <= 1.15


def test_plan_placements_last_uses_video_end():
    segs = [{"start": 0.0, "end": 1.0}]
    plans = plan_placements(segs, [3000], video_ms=10000)
    assert plans[0]["ratio"] == 1.0


def test_purge_expired_deletes_old_keeps_fresh(tmp_path):
    from datetime import datetime, timedelta
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from app.models.entities import DubVideo
    import app.services.dub_service as dub

    engine = create_engine("sqlite://")
    DubVideo.__table__.create(bind=engine)

    old_file = tmp_path / "old.mp4"
    old_file.write_bytes(b"x")
    fresh_file = tmp_path / "fresh.mp4"
    fresh_file.write_bytes(b"y")

    now = datetime.utcnow()
    with Session(engine) as s:
        old = DubVideo(youtube_url=None, title="old", voice_id="v", video_path=str(old_file),
                       created_at=now - timedelta(days=dub.DUB_RETENTION_DAYS + 5))
        fresh = DubVideo(youtube_url=None, title="fresh", voice_id="v", video_path=str(fresh_file),
                         created_at=now)
        missing = DubVideo(youtube_url=None, title="missing", voice_id="v",
                           video_path=str(tmp_path / "gone.mp4"),
                           created_at=now - timedelta(days=dub.DUB_RETENTION_DAYS + 10))
        s.add_all([old, fresh, missing])
        s.commit()

        purged = dub.purge_expired(s)

        assert purged == 2  # old + missing
        remaining = s.scalars(select(DubVideo)).all()
        assert [d.title for d in remaining] == ["fresh"]

    assert not old_file.exists()      # file removed
    assert fresh_file.exists()        # fresh kept


def test_download_format_plays_on_phones_and_keeps_shorts_sharp():
    """Against a real yt-dlp selection: H.264 rather than AV1, and a vertical Short
    gets its 480x854 version, not the 240x426 one."""
    import yt_dlp
    import app.services.dub_service as dub

    def fmt(fid, w, h, vcodec="none", acodec="none", ext="mp4"):
        return {"format_id": fid, "url": f"https://x/{fid}", "ext": ext, "width": w, "height": h,
                "vcodec": vcodec, "acodec": acodec, "protocol": "https", "tbr": (h or 100)}

    def pick(formats):
        opts = {"quiet": True, "simulate": True, "format": dub._FORMAT, "format_sort": dub._FORMAT_SORT}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.process_ie_result(
                {"id": "a", "title": "t", "extractor": "x", "extractor_key": "X", "formats": formats}, download=False)
        return info["format_id"]

    audio = fmt("140", None, None, acodec="mp4a.40.2", ext="m4a")
    assert pick([audio, fmt("397", 854, 480, "av01.0.04M.08"), fmt("135", 854, 480, "avc1.4D401F"),
                 fmt("136", 1280, 720, "avc1.4D401F")]) == "135+140"
    # Format 18 has sound built in, possibly an auto-dubbed language: never prefer it.
    assert pick([audio, fmt("18", 640, 360, "avc1.42001E", "mp4a.40.2"), fmt("134", 640, 360, "avc1.4D401E")]) == "134+140"
    assert pick([audio, fmt("133", 240, 426, "avc1.4D4015"), fmt("135", 480, 854, "avc1.4D401F"),
                 fmt("137", 1080, 1920, "avc1.640028")]) == "135+140"


def _tts_env(monkeypatch, tts):
    import app.services.dub_service as dub
    import app.services.podcast_service as ps

    monkeypatch.setattr(ps, "_tts_bytes", tts)
    monkeypatch.setattr(dub, "_TTS_MIN_INTERVAL", 0)
    return dub


def test_synthesize_lines_survives_one_bad_line_and_reuses_paid_ones(monkeypatch, tmp_path):
    calls = []

    def tts(text, *a, **k):
        calls.append(text)
        if text == "坏":
            raise ValueError("MiniMax TTS error 1026: sensitive content")
        return text.encode()

    dub = _tts_env(monkeypatch, tts)
    args = ("v", 1.0, tmp_path / "tts", "k", "g", "m", "b")
    clips = dub.synthesize_lines(["一", "坏", "", "三"], *args)
    assert [c.read_bytes().decode() if c else None for c in clips] == ["一", None, None, "三"]
    assert calls.count("坏") == 1  # pointless to retry a rejected text

    calls.clear()
    dub.synthesize_lines(["一", "坏", "", "三"], *args)
    assert calls == ["坏"]


def test_synthesize_lines_stops_at_once_when_the_balance_is_empty(monkeypatch, tmp_path):
    calls = []

    def tts(text, *a, **k):
        calls.append(text)
        raise ValueError("MiniMax TTS error 1008: insufficient balance")

    dub = _tts_env(monkeypatch, tts)
    with pytest.raises(ValueError, match="余额不足"):
        dub.synthesize_lines([f"第{i}句" for i in range(100)], "v", 1.0, tmp_path, "k", "g", "m", "b")
    assert len(calls) <= 2 * dub._TTS_CONCURRENCY


@pytest.mark.parametrize(("error", "voice"), [
    ("connection reset", "News"),
    ("MiniMax TTS error 1000: unknown error", "News"),
    ("MiniMax TTS error 1002: rate limit", "News"),
    ("MiniMax TTS error 2054: voice id not exist", "Chinese (Mandarin)_Radio_Host"),
])
def test_only_a_wrong_voice_is_replaced(monkeypatch, error, voice):
    """An outage used to swap the chosen voice for the whole video."""
    def tts(*a, **k):
        raise ValueError(error)

    dub = _tts_env(monkeypatch, tts)
    assert dub._resolve_dub_voice("News", "k", "g", "m", "b") == voice


def test_voicing_stops_within_a_second_when_the_server_shuts_down(monkeypatch, tmp_path):
    import threading
    import time
    from app.services import toolkit_jobs as jobs

    calls = []
    dub = _tts_env(monkeypatch, lambda text, *a, **k: calls.append(text) or b"x")
    monkeypatch.setattr(dub, "_TTS_MIN_INTERVAL", 30)
    threading.Timer(0.3, jobs._stop.set).start()
    began = time.monotonic()
    try:
        with pytest.raises(jobs.JobInterrupted):
            dub.synthesize_lines([f"第{i}句" for i in range(20)], "v", 1.0, tmp_path, "k", "g", "m", "b")
    finally:
        jobs._stop.clear()
    assert time.monotonic() - began < 2 and len(calls) <= 1


@pytest.mark.parametrize(("name", "args", "codec", "tag"), [
    ("odd.webm", ["-c:v", "libvpx", "-s", "321x241", "-c:a", "libopus"], "h264", "avc1"),
    ("old.avi", ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "mp3"], "h264", "avc1"),
    ("hevc.mkv", ["-c:v", "libx265", "-pix_fmt", "yuv420p", "-x265-params", "log-level=none", "-c:a", "aac"], "hevc", "hvc1"),
])
def test_compose_gives_a_file_phones_can_play(tmp_path, name, args, codec, tag):
    import subprocess
    import app.services.dub_service as dub

    src, voice, out = tmp_path / name, tmp_path / "v.pcm", tmp_path / "o.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240:r=10",
                    "-f", "lavfi", "-i", "sine=d=3", *args, str(src)], check=True)
    voice.write_bytes(bytes(3000 * 64))
    assert dub.compose(str(src), str(voice), str(out)) == 3
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,codec_tag_string",
                              "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()
    assert streams[0] == f"{codec},{tag}" and streams[1].startswith("aac")


def test_explain_gives_actionable_messages():
    from app.services import ytdlp_util

    limited = "Video unavailable. This content isn't available, try again later. The current session has been rate-limited"
    assert ytdlp_util.explain(Exception(limited)) == ytdlp_util.BLOCKED
    assert "地区" in ytdlp_util.explain(Exception("The uploader has not made this video available in your country"))

    assert "私享" in ytdlp_util.explain(Exception("ERROR: [youtube] a: Private video. Sign in if you've been granted access"))
    assert "年龄" in ytdlp_util.explain(Exception("Sign in to confirm your age. This video may be inappropriate for some users."))
    assert "上传" in ytdlp_util.explain(Exception("Sign in to confirm you're not a bot"))
