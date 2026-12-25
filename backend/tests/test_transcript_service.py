"""Captions first, sound second, and never twice for the same video."""
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from youtube_transcript_api import TranscriptsDisabled, VideoUnavailable

from app.models.entities import ToolkitJob, VideoTranscript
from app.services import scribe_service, speech_text, toolkit_jobs as jobs, transcript_service as svc

URL = "https://www.youtube.com/watch?v=aB1cD2eF3g4"


def _track(language, generated, *texts):
    snippets = [SimpleNamespace(text=t, start=i * 2.0, duration=2.0) for i, t in enumerate(texts)]
    return SimpleNamespace(language_code=language, is_generated=generated, fetch=lambda: snippets)


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (ToolkitJob, VideoTranscript):
        model.__table__.create(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(jobs, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(svc.time, "sleep", lambda s: None)
    monkeypatch.setattr(svc, "fetch_title", lambda video_id: "标题")
    jobs._stop.clear()
    context = jobs.JobContext(1, "scribe", {}, session)
    context.workdir.mkdir(parents=True)
    return context


def _captions(monkeypatch, *outcomes):
    """Each attempt gets the next outcome: a list of tracks, or an error."""
    tried = []

    def build():
        outcome = outcomes[len(tried)]
        tried.append(1)

        def listing(video_id):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return SimpleNamespace(list=listing), SimpleNamespace(spoken=None)

    monkeypatch.setattr(svc, "_build_api", build)
    return tried


def test_captions_are_used_and_kept_for_the_next_tool(ctx, monkeypatch):
    tried = _captions(monkeypatch, [_track("en", True, "hello\nthere", " ")])
    first = svc.get_transcript(ctx, URL)
    assert first == {"title": "标题", "source": "captions", "cues": [{"start": 0.0, "end": 2.0, "text": "hello there"}]}
    assert svc.get_transcript(ctx, URL) == first
    assert len(tried) == 1


def test_a_blocked_address_is_retried_with_a_fresh_one(monkeypatch):
    monkeypatch.setattr(svc.time, "sleep", lambda s: None)
    tried = _captions(monkeypatch, RuntimeError("429"), [_track("en", True, "ok")])
    assert svc.fetch_captions("aB1cD2eF3g4")[0]["text"] == "ok"
    assert len(tried) == 2


@pytest.mark.parametrize(("tracks", "expected"), [
    # Korean video with translated English subtitles: the Korean is what was said.
    ([_track("en", False, "translated"), _track("ko", True, "원본")], "원본"),
    ([_track("en", True, "auto"), _track("en-GB", False, "by hand")], "by hand"),
    ([_track("en", False, "translated"), _track("zh-Hans", False, "原文")], "原文"),
    ([_track("fr", False, "bonjour")], "bonjour"),
])
def test_the_spoken_language_wins(monkeypatch, tracks, expected):
    _captions(monkeypatch, tracks)
    assert svc.fetch_captions("aB1cD2eF3g4", "一个中文标题")[0]["text"] == expected


def _dubbed_player_reply():
    def fmt(track_id, name):
        return {"itag": 139, "audioTrack": {"id": track_id, "displayName": name, "audioIsDefault": name == "Arabic"}}
    return {"streamingData": {"adaptiveFormats": [
        {"itag": 135}, fmt("ar.10", "Arabic"), fmt("en-US.4", "English (US) original"), fmt("es-US.10", "Spanish")]}}


def test_automatic_dubs_are_not_mistaken_for_the_original():
    """An English tutorial with twenty automatic dubs came back in Arabic."""
    tracks = [_track("ar", True, "عربي"), _track("es", True, "hola"), _track("en", True, "hello"), _track("fr", False, "salut")]
    spoken = svc.original_language(_dubbed_player_reply())
    assert spoken == "en"
    assert svc._pick_track(tracks, "Master Google Antigravity", spoken).language_code == "en"
    with pytest.raises(svc.NoCaptions):  # not known: the sound decides, not the first in the list
        svc._pick_track(tracks, "Master Google Antigravity", None)
    assert svc.original_language({"streamingData": {"adaptiveFormats": [{"itag": 140}]}}) is None
    assert svc.original_language({}) is None


def test_the_session_reads_the_original_language_off_the_player_reply(monkeypatch):
    import json as jsonlib

    def send(self, request, **k):
        response = svc.requests.Response()
        response.status_code, response._content, response.url = 200, jsonlib.dumps(_dubbed_player_reply()).encode(), request.url
        response.request = request
        return response

    monkeypatch.setattr(svc.requests.adapters.HTTPAdapter, "send", send)
    _, session = svc._build_api()
    session.get("https://www.youtube.com/watch?v=x")
    assert session.spoken is None
    session.post("https://www.youtube.com/youtubei/v1/player?key=k", json={})
    assert session.spoken == "en"


def test_when_the_language_is_unclear_the_sound_decides(monkeypatch):
    _captions(monkeypatch, [_track("fr", False, "bonjour"), _track("en", False, "hello")])
    with pytest.raises(svc.NoCaptions):
        svc.fetch_captions("aB1cD2eF3g4", "Paris")


def test_rolling_captions_do_not_overlap(monkeypatch):
    rolling = SimpleNamespace(language_code="en", is_generated=True, fetch=lambda: [
        SimpleNamespace(text="One. Two", start=0.0, duration=5.0), SimpleNamespace(text="three.", start=2.0, duration=5.0)])
    _captions(monkeypatch, [rolling])
    cues = svc.fetch_captions("aB1cD2eF3g4")
    assert [(c["start"], c["end"]) for c in cues] == [(0, 2), (2, 7)]
    starts = [line.split(" --> ")[0] for line in speech_text.to_subtitles(cues).splitlines() if "-->" in line]
    assert starts == sorted(starts)


def test_a_silent_proxy_times_out():
    import socket
    server = socket.create_server(("127.0.0.1", 0))  # accepts, never answers
    session = svc._Session()
    session.trust_env = False
    with pytest.raises(svc.requests.exceptions.Timeout):
        session.get(f"http://127.0.0.1:{server.getsockname()[1]}/", timeout=(1, 0.2))
    seen = {}
    session.send = lambda request, **k: seen.update(k) or (_ for _ in ()).throw(OSError())
    with pytest.raises(OSError):
        session.get("http://127.0.0.1/")
    assert seen["timeout"] == (10, 30)


def test_cancel_is_noticed_between_attempts(monkeypatch):
    def cancelled():
        raise jobs.JobCancelled()

    with pytest.raises(jobs.JobCancelled):
        svc.fetch_captions("aB1cD2eF3g4", check=cancelled)


def test_a_missing_title_is_looked_up_again(ctx, monkeypatch):
    monkeypatch.setattr(svc, "fetch_title", lambda video_id: "")
    _captions(monkeypatch, [_track("en", True, "hi")])
    assert svc.get_transcript(ctx, URL)["title"] == ""
    monkeypatch.setattr(svc, "fetch_title", lambda video_id: "找到了")
    assert svc.get_transcript(ctx, URL)["title"] == "找到了"


def test_a_video_that_is_gone_is_not_tried_six_times(monkeypatch):
    tried = _captions(monkeypatch, VideoUnavailable("x"))
    with pytest.raises(svc.NoCaptions):
        svc.fetch_captions("aB1cD2eF3g4")
    assert len(tried) == 1


@pytest.mark.parametrize("outcomes", [[TranscriptsDisabled("x")], [RuntimeError("blocked")] * svc._MAX_ATTEMPTS, [[]]])
def test_without_captions_the_sound_is_transcribed(ctx, monkeypatch, outcomes):
    cues = [{"start": 0, "end": 5, "text": "from audio"}]
    _captions(monkeypatch, *outcomes)
    monkeypatch.setattr(scribe_service, "download_audio", lambda url, out, progress: ("下载的标题", "a.mp3"))
    monkeypatch.setattr(speech_text, "transcribe", lambda *a, **k: cues)
    assert svc.get_transcript(ctx, URL) == {"title": "下载的标题", "source": "audio", "cues": cues}


def test_title_lookup_never_fails(monkeypatch):
    monkeypatch.setattr(svc.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    assert svc.fetch_title("aB1cD2eF3g4") == ""


def test_webshare_proxy_config_accepts_correct_kwargs():
    """WebshareProxyConfig uses proxy_username/proxy_password."""
    from youtube_transcript_api.proxies import WebshareProxyConfig
    # Must not raise TypeError
    cfg = WebshareProxyConfig(proxy_username="user", proxy_password="pass")
    assert cfg is not None
