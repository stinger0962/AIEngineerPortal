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


@pytest.fixture
def slow_site():
    """A real HTTP server: the first two connections trickle, later ones are fast."""
    import http.server
    import threading
    import time

    body = bytes(range(256)) * 40_000  # 10 MB
    served = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_HEAD(self):
            self._head(0)

        def _head(self, start):
            self.send_response(206 if start else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(body) - start))
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
            self.end_headers()

        def do_GET(self):
            asked = self.headers.get("Range", "")
            start = int(asked.split("=")[1].split("-")[0]) if asked.startswith("bytes=") else 0
            self._head(start)
            served.append(start)
            slow = len([s for s in served]) <= 4
            try:
                for at in range(start, len(body), 20_000):
                    self.wfile.write(body[at:at + 20_000])
                    if slow:
                        time.sleep(0.1)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v.mp4", body, served
    server.shutdown()


def test_a_slow_connection_is_swapped_and_the_download_continues(monkeypatch, tmp_path, slow_site):
    url, body, served = slow_site
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "WEBSHARE_PROXY_USERNAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ytdlp_util, "_SPEED_WINDOW_S", 0.5)
    monkeypatch.setattr(ytdlp_util, "_MIN_BYTES_PER_S", 400_000)
    seen = []
    ytdlp_util.download(url, {"outtmpl": str(tmp_path / "v.%(ext)s")}, lambda done, total: seen.append(done))
    assert (tmp_path / "v.mp4").read_bytes() == body
    assert any(start > 0 for start in served)  # continued, not started over
    assert seen == sorted(seen)


def test_a_cancelled_download_stops(monkeypatch, tmp_path, slow_site):
    from app.services.toolkit_jobs import JobCancelled

    def cancel(done, total):
        raise JobCancelled()

    with pytest.raises(JobCancelled):
        ytdlp_util.download(slow_site[0], {"outtmpl": str(tmp_path / "v.%(ext)s")}, cancel)
