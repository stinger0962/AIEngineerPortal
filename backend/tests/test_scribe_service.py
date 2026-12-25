import pytest


def test_download_audio_uses_proxy_and_returns_title(monkeypatch, tmp_path):
    import app.services.scribe_service as svc
    monkeypatch.setenv("WEBSHARE_PROXY_USERNAME", "u")
    monkeypatch.setenv("WEBSHARE_PROXY_PASSWORD", "p")
    captured = {}

    class FakeYDL:
        def __init__(self, opts):
            captured["opts"] = opts
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def extract_info(self, url, download):
            (tmp_path / "scribe.mp3").write_bytes(b"audio")
            return {"title": "测试视频", "duration": 60}

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)

    title, path = svc.download_audio("https://youtu.be/abc12345678", str(tmp_path))
    assert title == "测试视频"
    assert path.endswith("scribe.mp3")
    assert "p.webshare.io" in captured["opts"]["proxy"]


def test_download_audio_failure_raises(monkeypatch, tmp_path):
    import app.services.scribe_service as svc

    class BoomYDL:
        def __init__(self, opts): ...
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def extract_info(self, url, download):
            raise RuntimeError("blocked")

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", BoomYDL)
    with pytest.raises(ValueError, match="暂时拒绝"):
        svc.download_audio("https://youtu.be/abc12345678", str(tmp_path))


def test_download_audio_refuses_very_long_videos(monkeypatch, tmp_path):
    """There was no limit at all: anyone could run up hours of Whisper."""
    from app.services import scribe_service as svc, ytdlp_util

    downloads = []

    def info(url, *, download, extra_opts=None):
        downloads.append(download)
        return {"title": "t", "duration": 3 * 3600}

    monkeypatch.setattr(ytdlp_util, "extract_info", info)
    with pytest.raises(ValueError, match="120 分钟"):
        svc.download_audio("u", str(tmp_path))
    assert downloads == [False]
