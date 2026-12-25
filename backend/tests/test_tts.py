import pytest

from app.services.tts import Minimax

MM = Minimax("k", "g", "m", "b")


def _tts_env(monkeypatch, tts):
    import app.services.podcast_service as ps
    from app.services import tts as svc

    monkeypatch.setattr(ps, "_tts_bytes", tts)
    monkeypatch.setattr(svc, "MIN_INTERVAL", 0)
    return svc


def test_synthesize_lines_survives_one_bad_line_and_reuses_paid_ones(monkeypatch, tmp_path):
    calls = []

    def tts(text, *a, **k):
        calls.append(text)
        if text == "坏":
            raise ValueError("MiniMax TTS error 1026: sensitive content")
        return text.encode()

    svc = _tts_env(monkeypatch, tts)
    args = (1.0, tmp_path / "tts", MM)
    clips = svc.synthesize_lines([(t, "v") for t in ("一", "坏", "", "三")], *args)
    assert [c.read_bytes().decode() if c else None for c in clips] == ["一", None, None, "三"]
    assert calls.count("坏") == 1  # pointless to retry a rejected text

    calls.clear()
    svc.synthesize_lines([(t, "v") for t in ("一", "坏", "", "三")], *args)
    assert calls == ["坏"]


def test_refused_lines_are_left_to_the_caller_however_many(monkeypatch, tmp_path):
    """Three refused lines used to end the job with "try again in a few minutes", for ever."""
    def tts(text, *a, **k):
        if text != "好":
            raise ValueError("MiniMax TTS error 1026: sensitive content")
        return b"x"

    svc = _tts_env(monkeypatch, tts)
    clips = svc.synthesize_lines([(t, "v") for t in ("坏1", "坏2", "坏3", "坏4", "好")], 1.0, tmp_path, MM)
    assert [bool(c) for c in clips] == [False] * 4 + [True]


def test_synthesize_lines_stops_at_once_when_the_balance_is_empty(monkeypatch, tmp_path):
    calls = []

    def tts(text, *a, **k):
        calls.append(text)
        raise ValueError("MiniMax TTS error 1008: insufficient balance")

    svc = _tts_env(monkeypatch, tts)
    with pytest.raises(ValueError, match="余额不足"):
        svc.synthesize_lines([(f"第{i}句", "v") for i in range(100)], 1.0, tmp_path, MM)
    assert len(calls) <= 2 * svc._CONCURRENCY


def test_voicing_stops_within_a_second_when_the_server_shuts_down(monkeypatch, tmp_path):
    import threading
    import time
    from app.services import toolkit_jobs as jobs

    calls = []
    svc = _tts_env(monkeypatch, lambda text, *a, **k: calls.append(text) or b"x")
    monkeypatch.setattr(svc, "MIN_INTERVAL", 30)
    threading.Timer(0.3, jobs._stop.set).start()
    began = time.monotonic()
    try:
        with pytest.raises(jobs.JobInterrupted):
            svc.synthesize_lines([(f"第{i}句", "v") for i in range(20)], 1.0, tmp_path, MM)
    finally:
        jobs._stop.clear()
    assert time.monotonic() - began < 2 and len(calls) <= 1
