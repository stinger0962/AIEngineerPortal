"""One timed transcript per YouTube video, for 炼, 织 and 录.

Captions are free and quick, so they come first. A video without captions (or whose
captions YouTube won't hand over right now) is downloaded and transcribed instead.
The result is stored, so the next tool gets it at once.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple

import requests
from sqlalchemy import delete, select
from youtube_transcript_api import NoTranscriptFound, TranscriptsDisabled, YouTubeTranscriptApi
from youtube_transcript_api._errors import AgeRestricted, InvalidVideoId, VideoUnavailable

from app.core.config import get_settings
from app.models.entities import VideoTranscript
from app.services import scribe_service, speech_text
from app.services.toolkit_jobs import JobContext
from app.services.youtube_url import youtube_video_id

logger = logging.getLogger(__name__)

# Webshare's residential proxy gives a STICKY exit IP per session, so the library's
# internal retries all hit the same (possibly YouTube-blocked) IP. A fresh api object
# per attempt means a new session and a new exit IP. About half of them work.
_MAX_ATTEMPTS = 6


class NoCaptions(Exception):
    """The video has no captions, or YouTube wouldn't give them to us."""


class _Session(requests.Session):
    """The captions library sets no timeout, and one silent proxy would then hold up
    every job behind it."""

    spoken: Optional[str] = None  # language of the video's original sound track, once known

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", (10, 30))
        response = super().request(method, url, **kwargs)
        if "/youtubei/v1/player" in url and response.ok:
            # The library reads only the captions out of this reply; the sound tracks
            # next to them tell the original apart from YouTube's automatic dubs.
            self.spoken = original_language(response.json())
        return response


def original_language(player: Dict) -> Optional[str]:
    """"en" for a player reply whose original sound is English; None if it doesn't say
    (which is normal for a video with a single sound track)."""
    for fmt in (player.get("streamingData") or {}).get("adaptiveFormats") or []:
        track = fmt.get("audioTrack") or {}
        language, _, kind = (track.get("id") or "").partition(".")
        if language and (kind == "4" or "original" in (track.get("displayName") or "").lower()):
            return language.split("-")[0]
    return None


def _build_api() -> Tuple[YouTubeTranscriptApi, _Session]:
    user = os.getenv("WEBSHARE_PROXY_USERNAME", "")
    password = os.getenv("WEBSHARE_PROXY_PASSWORD", "")
    proxy = None
    if user and password:
        from youtube_transcript_api.proxies import WebshareProxyConfig
        proxy = WebshareProxyConfig(proxy_username=user, proxy_password=password, retries_when_blocked=2)
    session = _Session()
    return YouTubeTranscriptApi(proxy_config=proxy, http_client=session), session


# A title in one of these scripts gives the video's language away.
_TITLE_SCRIPTS = (("ja", r"[\u3040-\u30ff]"), ("ko", r"[\uac00-\ud7a3]"), ("zh", r"[\u4e00-\u9fff]"),
                  ("ru", r"[\u0400-\u04ff]"), ("ar", r"[\u0600-\u06ff]"), ("hi", r"[\u0900-\u097f]"))


def _pick_track(tracks: List, title: str, spoken: Optional[str]):
    """The captions in the language actually spoken, so that a translation is never
    taken for the original. Hand-written ones win over generated ones.

    Generated captions exist once per sound track, and YouTube may have added twenty
    automatic dubs. So they give the language away only when there is a single one;
    otherwise it takes the original sound track, or a title in an unmistakable script.
    When nothing settles it, listen instead."""
    def language(track) -> str:
        return track.language_code.split("-")[0]

    generated = {language(t) for t in tracks if t.is_generated}
    every = {language(t) for t in tracks}
    if spoken is None and len(generated) == 1:
        spoken = next(iter(generated))
    if spoken is None and len(every) == 1:
        spoken = next(iter(every))
    if spoken is None:
        spoken = next((code for code, script in _TITLE_SCRIPTS if re.search(script, title)), None)
    match = sorted((t for t in tracks if language(t) == spoken), key=lambda t: t.is_generated)
    if not match:
        raise NoCaptions()
    return match[0]


def _fetch_cues(api: YouTubeTranscriptApi, session: _Session, video_id: str, title: str) -> List[Dict]:
    cues = []
    tracks = list(api.list(video_id))
    for s in _pick_track(tracks, title, session.spoken).fetch():
        text = re.sub(r"\s+", " ", s.text).strip()
        if text:
            cues.append({"start": round(s.start, 2), "end": round(s.start + s.duration, 2), "text": text})
    if not cues:
        raise NoCaptions()
    return speech_text.close_overlaps(cues)


def fetch_captions(video_id: str, title: str = "", check: Callable[[], None] = lambda: None) -> List[Dict]:
    """[{start, end, text}]. Raises NoCaptions when they can't be had; downloading the
    sound then either works or says properly what is wrong with the video."""
    for attempt in range(_MAX_ATTEMPTS):
        check()
        try:
            return _fetch_cues(*_build_api(), video_id, title)
        except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable, AgeRestricted, InvalidVideoId) as exc:
            raise NoCaptions() from exc
        except NoCaptions:
            raise
        except Exception as exc:  # noqa: BLE001 — blocked IP / region / 429 / network: try another exit IP
            logger.info("captions for %s, attempt %s: %s", video_id, attempt + 1, type(exc).__name__)
            if attempt < _MAX_ATTEMPTS - 1:
                time.sleep(1)
    raise NoCaptions()


def fetch_title(video_id: str) -> str:
    """The video's title from YouTube's oEmbed API; "" on any failure."""
    page = urllib.parse.quote(f"https://www.youtube.com/watch?v={video_id}", safe="")
    try:
        with urllib.request.urlopen(f"https://www.youtube.com/oembed?url={page}&format=json", timeout=5) as resp:
            return json.loads(resp.read()).get("title", "")
    except Exception:  # noqa: BLE001
        return ""


def plain_text(cues: List[Dict]) -> str:
    return " ".join(c["text"] for c in cues)


def get_transcript(ctx: JobContext, youtube_url: str) -> Dict:
    """{"title", "source": "captions" | "audio", "cues"} for a normalized link."""
    video_id = youtube_video_id(youtube_url)
    if video_id is None:
        raise ValueError("请输入有效的 YouTube 链接")
    ctx.report("extracting", "读取字幕")
    stored = _load(ctx, video_id)
    if stored:
        return stored
    title = fetch_title(video_id)
    try:
        result = {"title": title, "source": "captions", "cues": fetch_captions(video_id, title, ctx.check)}
    except NoCaptions:
        result = _from_audio(ctx, youtube_url)
    _store(ctx, video_id, result)
    return result


def _from_audio(ctx: JobContext, youtube_url: str) -> Dict:
    ctx.report("downloading", "没有字幕，下载声音")
    title, audio = ctx.step("audio", lambda: scribe_service.download_audio(
        youtube_url, str(ctx.workdir),
        lambda done, total: ctx.report("downloading", f"没有字幕，下载声音 {done / 1e6:.0f}/{total / 1e6:.0f} MB")))
    ctx.report("transcribing", "把声音转成文字")
    cues = speech_text.transcribe(
        audio, ctx.workdir / "speech", get_settings().openai_api_key, min_s=10, max_s=25,
        on_progress=lambda done, total: ctx.report("transcribing", f"把声音转成文字 {done}/{total} 段", done, total))
    return {"title": title, "source": "audio", "cues": cues}


def _load(ctx: JobContext, video_id: str) -> Optional[Dict]:
    with ctx.session_factory() as db:
        row = db.scalar(select(VideoTranscript).where(VideoTranscript.video_id == video_id))
        if row and not row.title:  # the lookup failed last time
            row.title = fetch_title(video_id)
            db.commit()
        return {"title": row.title, "source": row.source, "cues": row.cues} if row else None


def forget_transcript(db, youtube_url: str) -> None:
    """Deleting a transcript in 录 means the next run should fetch the captions afresh.
    One made from the audio stays: it cost money, and the other tools use it too."""
    db.execute(delete(VideoTranscript).where(
        VideoTranscript.video_id == youtube_video_id(youtube_url), VideoTranscript.source == "captions"))


def _store(ctx: JobContext, video_id: str, result: Dict) -> None:
    with ctx.session_factory() as db:
        db.add(VideoTranscript(video_id=video_id, **result))
        db.commit()
