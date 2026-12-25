"""Intake validation and normalization; no media or network access."""
import pytest

from app.services.podcast_service import normalize_youtube_url, validate_youtube_url

CANONICAL = "https://www.youtube.com/watch?v=aB1cD2eF3g4"


@pytest.mark.parametrize(("url", "expected"), [
    ("https://www.youtube.com/shorts/aB1cD2eF3g4?si=fixture", CANONICAL),
    (" https://m.youtube.com/shorts/aB1cD2eF3g4?feature=share ", CANONICAL),
    ("youtube.com/shorts/aB1cD2eF3g4", CANONICAL),
    (CANONICAL, CANONICAL),
    (CANONICAL + "&t=30s", CANONICAL),
    ("https://youtu.be/aB1cD2eF3g4?si=fixture", CANONICAL),
    ("https://www.youtube.com/watch?app=desktop&v=aB1cD2eF3g4&t=30s", CANONICAL),
    ("https://www.youtube.com/live/aB1cD2eF3g4?feature=share", CANONICAL),
    ("https://www.youtube.com/embed/aB1cD2eF3g4", CANONICAL),
    ("https://music.youtube.com/watch?v=aB1cD2eF3g4&list=x", CANONICAL),
    ("https://www.youtube.com/playlist?list=aB1cD2eF3g4", None),
    ("https://www.youtube.com/watch?v=aB1cD2eF3g4x", None),
    ("http://127.0.0.1:8766/a?x=youtube.com/watch?v=aB1cD2eF3g4", None),
    ("https://vimeo.com/123456", None),
    ("https://youtube.com.evil.test/shorts/aB1cD2eF3g4", None),
    ("https://evil.test/?url=https://youtube.com/shorts/aB1cD2eF3g4", None),
    ("https://youtube.com@evil.test/shorts/aB1cD2eF3g4", None),
    ("https://youtube.com/shorts/aB1cD2eF3g", None),
    ("https://youtube.com/shorts/aB1cD2eF3g4x", None),
    ("https://youtube.com/shorts/aB1cD2eF3g4/extra", None),
    ("https://youtube.com/shorts/", None),
])
def test_youtube_intake(url, expected):
    assert normalize_youtube_url(url) == expected
    assert validate_youtube_url(url) is (expected is not None)


def test_shorts_transcript_uses_the_same_video_id(monkeypatch):
    from app.services import podcast_service as svc

    monkeypatch.setattr(svc, "_build_transcript_api", lambda: object())
    monkeypatch.setattr(svc, "_fetch_transcript_text",
                        lambda api, video_id: f"synthetic {video_id}")
    monkeypatch.setattr(svc, "fetch_video_title", lambda url: url)

    assert svc.extract_transcript("https://www.youtube.com/shorts/aB1cD2eF3g4?si=fixture") == (
        CANONICAL, "synthetic aB1cD2eF3g4"
    )
