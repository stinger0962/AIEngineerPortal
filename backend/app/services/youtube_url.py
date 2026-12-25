"""Recognising YouTube video links."""
from __future__ import annotations

import re
from typing import List, Optional
from urllib.parse import parse_qs, urlsplit

_VIDEO_ID_RE = re.compile(r"[a-zA-Z0-9_-]{11}")
# Ends at Chinese punctuation, except brackets that open and close inside the link.
_LINK_RE = re.compile(r'https?://(?:[^\s<>"，。！？；、（）《》【】「」『』“”]|（[^\s（）]*）)+', re.IGNORECASE)
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


def shared_links(text: str) -> List[str]:
    """The links in what an app copies when sharing ("标题 https://…，复制打开")."""
    return [_trim(link) for link in _LINK_RE.findall(text)]


def _trim(link: str) -> str:
    """Without the punctuation of the sentence around it."""
    while link[-1] in ".,;:!?*'：" or (link[-1] in ")]" and link.count(link[-1]) > link.count("(" if link[-1] == ")" else "[")):
        link = link[:-1]
    return link


def youtube_video_id(text: str) -> Optional[str]:
    """The 11-character id of the first YouTube video link in the text (watch, youtu.be,
    Shorts, live, embed), or None. Keep in step with frontend/src/lib/youtube-url.ts."""
    links = [re.split(r"[^!-~]", link)[0] for link in shared_links(text)]
    return next(filter(None, map(_video_id, links or [text.strip()])), None)


def _video_id(candidate: str) -> Optional[str]:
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


def normalize_youtube_url(text: str) -> Optional[str]:
    """One plain watch link per video, whatever form was pasted; None if it isn't one."""
    video_id = youtube_video_id(text)
    return f"https://www.youtube.com/watch?v={video_id}" if video_id else None
