import pytest

from app.services import ytdlp_util


def _fake_ydl(monkeypatch, outcomes):
    """Each attempt pops one outcome: raise it if an exception, else return it."""
    import yt_dlp

    calls = []

    class FakeYDL:
        def __init__(self, opts):
            calls.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download):
            out = outcomes[len(calls) - 1]
            if isinstance(out, Exception):
                raise out
            return out

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(ytdlp_util.time, "sleep", lambda s: None)
    return calls


def test_build_opts_leaves_player_client_to_ytdlp():
    # Hardcoded clients went stale and broke every download; upstream's defaults
    # are updated with each yt-dlp release.
    assert "extractor_args" not in ytdlp_util.build_opts({"format": "best"})


@pytest.mark.parametrize("message", [
    "ERROR: [youtube] abc: No video formats found!; please report this issue",
    "ERROR: [youtube] abc: Requested format is not available. Use --list-formats",
    "ERROR: [youtube] abc: The page needs to be reloaded.",
])
def test_bad_session_errors_get_a_fresh_attempt(monkeypatch, message):
    calls = _fake_ydl(monkeypatch, [Exception(message), {"duration": 60}])
    assert ytdlp_util.extract_info("u", download=False) == {"duration": 60}
    assert len(calls) == 2


def test_genuine_content_error_still_fails_fast(monkeypatch):
    calls = _fake_ydl(monkeypatch, [Exception("ERROR: [youtube] abc: Private video"), {}])
    with pytest.raises(Exception, match="Private video"):
        ytdlp_util.extract_info("u", download=False)
    assert len(calls) == 1


def test_js_runtime_for_youtube_challenges_is_installed():
    # Without these yt-dlp silently falls back to fewer YouTube clients.
    import shutil

    import yt_dlp_ejs  # noqa: F401

    assert shutil.which("deno")
