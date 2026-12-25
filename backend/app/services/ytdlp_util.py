"""Shared yt-dlp helpers: residential proxy + per-attempt exit-IP rotation.

YouTube blocks many residential exit IPs at any moment and answers with "Sign in
to confirm you're not a bot", or with a video that has no playable formats. A
single yt-dlp call is therefore a coin flip, so we retry with a FRESH
``YoutubeDL`` (=> fresh session => fresh exit IP) per attempt.

Which YouTube player clients work changes every few months. yt-dlp picks them; do
not hardcode ``player_client`` here. When downloads break, bump the yt-dlp pin in
requirements.txt.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 5
_RETRY_SLEEP_S = 0.8
_SPEED_WINDOW_S = 12
_MIN_BYTES_PER_S = 150_000
_MAX_SLOW_SWAPS = 8

# Substrings meaning "this exit IP or session is blocked / degraded" — a fresh one may
# succeed, so retry. Genuine content errors (private / unavailable / age /
# members-only) lack these markers and therefore fail fast.
_RETRYABLE_MARKERS = (
    "sign in to confirm",
    "not a bot",
    "confirm you're not",
    "http error 429",
    "too many requests",
    "http error 403",
    "forbidden",
    "blocked",
    "rate limit",
    "temporarily",
    "timed out",
    "timeout",
    "unable to download webpage",
    "requested format is not available",
    "page needs to be reloaded",
)


def proxy_url() -> Optional[str]:
    user = os.getenv("WEBSHARE_PROXY_USERNAME", "")
    pw = os.getenv("WEBSHARE_PROXY_PASSWORD", "")
    return f"http://{user}:{pw}@p.webshare.io:80" if user and pw else None


def build_opts(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Base yt-dlp opts: quiet + residential proxy (when configured). ``extra`` (format / outtmpl /
    postprocessors …) is merged on top."""
    opts: Dict[str, Any] = {"quiet": True, "no_warnings": True, "noplaylist": True}
    proxy = proxy_url()
    if proxy:
        opts["proxy"] = proxy
    if extra:
        opts.update(extra)
    return opts


def _retryable(exc: Exception) -> bool:
    s = str(exc).lower()
    return any(m in s for m in _RETRYABLE_MARKERS)


# yt-dlp wording -> what to tell the user. Checked in order.
_EXPLANATIONS = (
    (("private video",), "这是私享视频，网站看不到。"),
    (("members-only", "members only", "join this channel"), "这个视频只对频道会员开放。"),
    (("confirm your age", "age-restricted", "inappropriate for some users"), "这个视频有年龄限制，需要登录才能看，网站下载不了。"),
    (("premieres in", "live event will begin", "is not currently live"), "这个视频还没开播，等有了回放再来。"),
    (("not available in your country", "blocked it in your country", "available in your country", "geo restrict"), "这个视频限制了地区，网站下载不了。"),
    (("copyright", "removed by the uploader", "video unavailable", "account associated with this video", "no longer available"),
     "这个视频已经下架或不可用。"),
)
BLOCKED = "YouTube 暂时拒绝了下载。请过几分钟点“重试”，或者把视频下载到手机或电脑，改用“上传”。"


def explain(exc: Exception) -> str:
    """Turn a yt-dlp failure into something the user can act on."""
    text = str(exc).lower()
    if "rate-limited" in text or "try again later" in text:  # also says "Video unavailable"
        return BLOCKED
    for markers, message in _EXPLANATIONS:
        if any(m in text for m in markers):
            return message
    return BLOCKED


def probe(youtube_url: str, max_seconds: int) -> int:
    """The video's length in seconds, without downloading it. Raises ValueError (worded
    for the user) when it can't be read, is still live, or is too long."""
    try:
        info = extract_info(youtube_url, download=False)
    except Exception as exc:
        raise ValueError(explain(exc)) from exc
    if info.get("is_live") or info.get("live_status") == "is_upcoming":
        raise ValueError("这是还没结束的直播，等有了回放再来。")
    seconds = int(info.get("duration") or 0)
    if seconds <= 0:
        raise ValueError("无法读取视频时长。")
    if seconds > max_seconds:
        raise ValueError(f"视频超过 {max_seconds // 60} 分钟上限，请换更短的视频。")
    return seconds


class _TooSlow(Exception):
    """This exit IP is slow; another one can carry on with the same partial file."""


def _speed_watch(may_rotate: Callable[[], bool]) -> Callable[[Dict[str, Any]], None]:
    """A progress hook that gives up on a slow connection."""
    window: Dict[str, Any] = {}

    def hook(d: Dict[str, Any]) -> None:
        if d.get("status") != "downloading":
            return
        now, got = time.monotonic(), int(d.get("downloaded_bytes") or 0)
        if window.get("file") != d.get("filename"):
            window.update(file=d.get("filename"), since=now, bytes=got)
            return
        if now - window["since"] < _SPEED_WINDOW_S:
            return
        speed = (got - window["bytes"]) / (now - window["since"])
        window.update(since=now, bytes=got)
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if speed < _MIN_BYTES_PER_S and total - got > _MIN_BYTES_PER_S * 20 and may_rotate():
            raise _TooSlow(f"{speed / 1000:.0f} KB/s")

    return hook


def download(
    youtube_url: str, extra_opts: Dict[str, Any], on_progress: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, Any]:
    """Download through whichever exit IPs are fast enough. Residential IPs range from
    30 KB/s to several MB/s, so a slow one is swapped and the partial file continued.
    ``on_progress(done, total)`` gets bytes; an exception from it ends the download."""
    left = _MAX_SLOW_SWAPS

    def may_rotate() -> bool:
        nonlocal left
        left -= 1
        return left >= 0

    def report(d: Dict[str, Any]) -> None:
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if on_progress and d.get("status") == "downloading" and total:
            on_progress(int(d.get("downloaded_bytes") or 0), int(total))

    while True:
        opts = {**extra_opts, "progress_hooks": [report, _speed_watch(may_rotate)]}
        try:
            return extract_info(youtube_url, download=True, extra_opts=opts)
        except _TooSlow as exc:
            logger.info("yt-dlp: %s is too slow, trying another exit IP", exc)


def extract_info(
    youtube_url: str,
    *,
    download: bool,
    extra_opts: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run yt-dlp ``extract_info`` with a fresh session (=> fresh Webshare exit
    IP) per attempt, retrying past bot-detected / rate-limited exit IPs. Returns
    the info dict; re-raises the last yt-dlp exception once attempts are exhausted.
    """
    import yt_dlp

    last: Optional[Exception] = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            with yt_dlp.YoutubeDL(build_opts(extra_opts)) as ydl:
                return ydl.extract_info(youtube_url, download=download)
        except Exception as exc:  # classify by message; rotate IP and retry if transient
            last = exc
            if _retryable(exc) and attempt < _MAX_ATTEMPTS - 1:
                time.sleep(_RETRY_SLEEP_S)
                continue
            raise
    assert last is not None  # pragma: no cover
    raise last
