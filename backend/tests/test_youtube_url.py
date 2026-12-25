"""Intake validation and normalization; no media or network access."""
import pytest

from app.services.youtube_url import normalize_youtube_url, shared_links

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
    ("看看这个视频 https://youtu.be/aB1cD2eF3g4?si=fixture 复制打开", CANONICAL),
    ("看看这个https://youtu.be/aB1cD2eF3g4，很好", CANONICAL),
    ("https://youtu.be/aB1cD2eF3g4。", CANONICAL),
    ("https://youtu.be/aB1cD2eF3g4复制打开", CANONICAL),
    ("[标题](https://youtu.be/aB1cD2eF3g4)", CANONICAL),
    ("「https://youtu.be/aB1cD2eF3g4」", CANONICAL),
    ("原文 https://example.com/a 视频 https://youtu.be/aB1cD2eF3g4", CANONICAL),
    ("看看这个 https://vimeo.com/123456", None),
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


@pytest.mark.parametrize(("text", "links"), [
    ("https://example.com/a，写得好", ["https://example.com/a"]),
    ("(https://example.com/a_(b)) 和「https://example.com/c?d=1&e=2」。", ["https://example.com/a_(b)", "https://example.com/c?d=1&e=2"]),
    ("https://zh.wikipedia.org/wiki/重力（物理）", ["https://zh.wikipedia.org/wiki/重力（物理）"]),
    ("https://en.wikipedia.org/wiki/Moore's_law", ["https://en.wikipedia.org/wiki/Moore's_law"]),
    ("没有链接", []),
])
def test_links_are_found_in_a_sentence(text, links):
    assert shared_links(text) == links
