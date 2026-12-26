"""What a share link opens: one dubbed video, without the passcode. Nothing here accepts
an id, changes anything or lists anything."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.entities import DubVideo
from app.services.speech_text import to_subtitles

router = APIRouter(prefix="/shared", tags=["shared"])

# Always ask the server again, so that a link stops working the moment it is switched off.
_FRESH = {"Cache-Control": "private, no-cache"}


def _shared(token: str, db: Session = Depends(get_db)) -> DubVideo:
    d = db.scalar(select(DubVideo).where(DubVideo.share_token == token))
    if d is None or not Path(d.video_path).exists():
        raise HTTPException(status_code=404, detail="这个链接已经失效了。")
    return d


@router.get("/{token}")
def info(d: DubVideo = Depends(_shared)):
    return {"title": d.title, "youtube_url": d.youtube_url, "has_subtitles": bool(d.cues)}


@router.get("/{token}/video")
def video(d: DubVideo = Depends(_shared)):
    return FileResponse(path=d.video_path, media_type="video/mp4", headers=_FRESH)


@router.get("/{token}/subtitles")
def subtitles(d: DubVideo = Depends(_shared)):
    if not d.cues:
        raise HTTPException(status_code=404, detail="这个视频没有字幕")
    return PlainTextResponse(to_subtitles(d.cues, "vtt", max_chars=26), media_type="text/vtt", headers=_FRESH)
