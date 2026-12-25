import pytest


@pytest.mark.parametrize(("info", "message"), [
    ({"duration": 1900}, "30 分钟"),
    ({"duration": 0}, "时长"),
    ({"is_live": True, "duration": None}, "直播"),
])
def test_probe_refuses_what_cannot_be_dubbed(monkeypatch, info, message):
    import app.services.dub_service as dub
    from app.services import ytdlp_util

    monkeypatch.setattr(ytdlp_util, "extract_info", lambda url, download: info)
    with pytest.raises(ValueError, match=message):
        ytdlp_util.probe("u", dub.MAX_DURATION_S)


def test_probe_returns_seconds(monkeypatch):
    from app.services import ytdlp_util

    monkeypatch.setattr(ytdlp_util, "extract_info", lambda url, download: {"duration": 993})
    assert ytdlp_util.probe("u", 1200) == 993


def test_extract_segments_returns_whole_sentences(monkeypatch, tmp_path):
    import app.services.dub_service as dub

    monkeypatch.setattr(dub.speech_text, "transcribe", lambda *a, **k: [{"start": 0, "end": 10, "text": "One two. Three."}])
    out = dub.extract_segments("video.mp4", tmp_path, "k")
    assert [s["text"] for s in out] == ["One two.", "Three."]
    assert out[0]["start"] == 0 and 5 < out[1]["start"] < 7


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
        stdout = "1900.0"

    monkeypatch.setattr(dub.subprocess, "run", lambda *a, **k: R())
    with pytest.raises(ValueError, match="30 分钟"):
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


def test_the_last_line_may_outlast_the_picture():
    segs = [{"start": 0.0, "end": 1.0}, {"start": 5.0, "end": 9.0}]
    last = plan_placements(segs, [2000, 6500], video_ms=10000)[1]
    assert last["ratio"] == 1.15 and last["pos"] + last["dur"] == 10652
    assert plan_placements(segs, [2000, 9750], video_ms=10000)[1]["dur"] == 7500  # faster only to fit the tail
    assert plan_placements(segs, [2000, 20000], video_ms=10000)[1]["ratio"] == 1.4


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

    def pick(formats, quality=480):
        opts = {"quiet": True, "simulate": True, "format": dub._FORMAT, "format_sort": dub.format_sort(quality)}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.process_ie_result(
                {"id": "a", "title": "t", "extractor": "x", "extractor_key": "X", "formats": formats}, download=False)
        return info["format_id"]

    audio = fmt("140", None, None, acodec="mp4a.40.2", ext="m4a")
    assert pick([audio, fmt("397", 854, 480, "av01.0.04M.08"), fmt("135", 854, 480, "avc1.4D401F"),
                 fmt("136", 1280, 720, "avc1.4D401F")]) == "135+140"
    assert pick([audio, fmt("135", 854, 480, "avc1.4D401F"), fmt("136", 1280, 720, "avc1.4D401F")], 720) == "136+140"
    small = {**fmt("139", None, None, acodec="mp4a.40.5", ext="m4a"), "abr": 48, "language": "en", "language_preference": 10}
    big = {**audio, "abr": 129, "language": "en", "language_preference": 10}
    dubbed = {**small, "format_id": "139-ar", "language": "ar", "language_preference": -1}
    video = fmt("135", 854, 480, "avc1.4D401F")
    assert pick([dubbed, small, big, video]) == "135+139"
    assert pick([dubbed, big, video]) == "135+140"  # the original language matters more than size
    # Format 18 has sound built in, possibly an auto-dubbed language: never prefer it.
    assert pick([audio, fmt("18", 640, 360, "avc1.42001E", "mp4a.40.2"), fmt("134", 640, 360, "avc1.4D401E")]) == "134+140"
    assert pick([audio, fmt("133", 240, 426, "avc1.4D4015"), fmt("135", 480, 854, "avc1.4D401F"),
                 fmt("137", 1080, 1920, "avc1.640028")]) == "135+140"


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

    import app.services.dub_service as dub
    import app.services.podcast_service as ps
    from app.services import tts as speech

    monkeypatch.setattr(ps, "_tts_bytes", tts)
    monkeypatch.setattr(speech, "MIN_INTERVAL", 0)
    assert dub.resolve_voice("News", speech.Minimax("k", "g", "m", "b")) == voice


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
    voice.write_bytes(bytes(5100 * 64))  # the last frame stays until the voice has finished
    assert dub.compose(str(src), str(voice), str(out), tail_ms=2100) == 5
    picture = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=duration",
                              "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    assert 4.7 < float(picture) < 5.3
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,codec_tag_string",
                              "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()
    assert streams[0] == f"{codec},{tag}" and streams[1].startswith("aac")


def test_a_phone_video_filmed_upright_is_accepted(tmp_path):
    """ffprobe reports these a little differently, and they used to be refused as "no picture"."""
    import subprocess
    import app.services.dub_service as dub

    flat, upright, voice, out = (tmp_path / n for n in ("a.mp4", "b.mov", "v.pcm", "o.mp4"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2:s=320x240:r=10", "-f", "lavfi",
                    "-i", "sine=d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(flat)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation:v", "90", "-i", str(flat), "-c", "copy", str(upright)], check=True)
    dub.require_picture_and_sound(str(upright))
    voice.write_bytes(bytes(2000 * 64))
    assert dub.compose(str(upright), str(voice), str(out)) == 2
    rotation = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream_side_data=rotation",
                               "-of", "default=nw=1:nk=1", str(out)], capture_output=True, text=True).stdout
    assert abs(int(rotation)) == 90


def test_a_picture_that_stands_still_at_the_end_is_held_even_longer(tmp_path):
    import subprocess
    import app.services.dub_service as dub

    src, voice, out = tmp_path / "slides.mp4", tmp_path / "v.pcm", tmp_path / "o.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=12:s=320x240:r=1/4", "-f", "lavfi",
                    "-i", "sine=d=12", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)], check=True)
    voice.write_bytes(bytes(14000 * 64))
    dub.compose(str(src), str(voice), str(out), tail_ms=2000)
    picture = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=duration",
                              "-of", "default=nw=1:nk=1", str(out)], capture_output=True, text=True).stdout
    assert 13.9 < float(picture) < 14.2


def test_explain_gives_actionable_messages():
    from app.services import ytdlp_util

    limited = "Video unavailable. This content isn't available, try again later. The current session has been rate-limited"
    assert ytdlp_util.explain(Exception(limited)) == ytdlp_util.BLOCKED
    assert "地区" in ytdlp_util.explain(Exception("The uploader has not made this video available in your country"))

    assert "私享" in ytdlp_util.explain(Exception("ERROR: [youtube] a: Private video. Sign in if you've been granted access"))
    assert "年龄" in ytdlp_util.explain(Exception("Sign in to confirm your age. This video may be inappropriate for some users."))
    assert "上传" in ytdlp_util.explain(Exception("Sign in to confirm you're not a bot"))
