"""Recognising YouTube video links."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import parse_qs, urlsplit

_VIDEO_ID_RE = re.compile(r"[a-zA-Z0-9_-]{11}")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


def youtube_video_id(url: str) -> Optional[str]:
    """The 11-character id of a copied YouTube link (watch, youtu.be, Shorts, live,
    embed), or None for anything else. Keep in step with frontend/src/lib/youtube-url.ts."""
    candidate = url.strip()
    if any(c.isspace() for c in candidate):
        return None
    if not candidate.lower().startswith(("http://", "https://")):
        candidate = "https://" + candidate
    try:
        parts = urlsplit(candidate)
    except ValueError:
        return None
    path = [p for p in parts.path.split("/") if p]
    host = parts.netloc.lower()
    video_id: Optional[str] = None
    if host in ("youtu.be", "www.youtu.be") and len(path) == 1:
        video_id = path[0]
    elif host in _HOSTS:
        if [p.lower() for p in path] == ["watch"]:
            video_id = (parse_qs(parts.query).get("v") or [None])[0]
        elif len(path) == 2 and path[0].lower() in ("shorts", "live", "embed"):
            video_id = path[1]
    return video_id if video_id and _VIDEO_ID_RE.fullmatch(video_id) else None


def normalize_youtube_url(url: str) -> Optional[str]:
    """One plain watch link per video, whatever form was pasted; None if it isn't one."""
    video_id = youtube_video_id(url)
    return f"https://www.youtube.com/watch?v={video_id}" if video_id else None
