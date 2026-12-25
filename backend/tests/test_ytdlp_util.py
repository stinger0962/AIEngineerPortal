"""Shared yt-dlp helper: let yt-dlp pick player clients, and rotate the exit IP on
errors that a fresh session can clear."""
import shutil

import pytest
import yt_dlp

from app.services import ytdlp_util

URL = "https://youtu.be/abc12345678"


def _fake_ydl(monkeypatch, outcomes):
    """Make each YoutubeDL session consume one outcome (an exception or an info dict)."""
    sessions = []

    class FakeYDL:
        def __init__(self, opts):
            sessions.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download):
            outcome = outcomes[len(sessions) - 1]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(ytdlp_util, "_RETRY_SLEEP_S", 0)
    return sessions


def test_player_clients_are_left_to_ytdlp():
    assert "extractor_args" not in ytdlp_util.build_opts({"format": "best"})


@pytest.mark.parametrize(
    "message",
    [
        "ERROR: [youtube] abc12345678: No video formats found!; please report this issue",
        "ERROR: [youtube] abc12345678: Requested format is not available. Use --list-formats",
        "ERROR: [youtube] abc12345678: The page needs to be reloaded.",
    ],
)
def test_transient_youtube_errors_retry_with_a_fresh_session(monkeypatch, message):
    sessions = _fake_ydl(monkeypatch, [yt_dlp.utils.DownloadError(message), {"duration": 12}])
    assert ytdlp_util.extract_info(URL, download=False) == {"duration": 12}
    assert len(sessions) == 2


def test_private_video_fails_without_retry(monkeypatch):
    sessions = _fake_ydl(monkeypatch, [yt_dlp.utils.DownloadError("ERROR: [youtube] abc12345678: Private video")])
    with pytest.raises(yt_dlp.utils.DownloadError, match="Private video"):
        ytdlp_util.extract_info(URL, download=False)
    assert len(sessions) == 1


def test_retries_stop_after_the_attempt_limit(monkeypatch):
    error = yt_dlp.utils.DownloadError("ERROR: [youtube] abc12345678: No video formats found!")
    sessions = _fake_ydl(monkeypatch, [error] * 10)
    with pytest.raises(yt_dlp.utils.DownloadError, match="No video formats found"):
        ytdlp_util.extract_info(URL, download=False)
    assert len(sessions) == ytdlp_util._MAX_ATTEMPTS


def test_js_challenge_solver_is_installed():
    """yt-dlp needs both its solver scripts and a JS runtime to use YouTube's web client."""
    import yt_dlp_ejs  # noqa: F401  (from yt-dlp[default])

    assert shutil.which("deno"), "deno is not on PATH"
