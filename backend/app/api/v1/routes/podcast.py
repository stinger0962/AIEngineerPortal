"""Podcast generation routes."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.routes.toolkit_jobs import start_job
from app.core.owner import is_owner
from app.db.session import get_db
from app.models.entities import PodcastEpisode
from app.services.podcast_service import NARRATION_CATALOG, my_voices
from app.services.toolkit_jobs import to_out
from app.services.youtube_url import normalize_youtube_url

router = APIRouter(prefix="/podcast", tags=["podcast"])


class GenerateRequest(BaseModel):
    youtube_url: str
    digest_length_mins: int = 5   # 5 or 10
    format: str = "single"        # "single" or "dialogue"
    voice_id: Optional[str] = None  # narration voice for single format; ignored for dialogue


class EpisodeOut(BaseModel):
    id: int
    youtube_url: str
    video_title: Optional[str]
    digest_length_mins: int
    format: str
    duration_secs: Optional[int]
    created_at: str


@router.post("/generate", status_code=202)
def generate_podcast(payload: GenerateRequest, db: Session = Depends(get_db)):
    """Start an episode in the background; the page follows /toolkit-jobs."""
    youtube_url = normalize_youtube_url(payload.youtube_url)
    if youtube_url is None:
        raise HTTPException(status_code=422, detail="请输入有效的 YouTube 链接")
    if payload.digest_length_mins not in (5, 10):
        raise HTTPException(status_code=422, detail="digest_length_mins must be 5 or 10")
    if payload.format not in ("single", "dialogue"):
        raise HTTPException(status_code=422, detail="format must be 'single' or 'dialogue'")
    return to_out(start_job(db, "podcast", {
        "youtube_url": youtube_url, "minutes": payload.digest_length_mins,
        "format": payload.format, "voice_id": payload.voice_id or "random",
    }))


@router.get("/voices")
def list_voices(request: Request):
    """Return the curated narration voice catalog for the single-narration dropdown; the
    owner's own voices only to the owner."""
    return (my_voices() if is_owner(request) else []) + NARRATION_CATALOG


@router.get("/episodes", response_model=List[EpisodeOut])
def list_episodes(db: Session = Depends(get_db)):
    """Return all episodes, newest first."""
    episodes = db.scalars(
        select(PodcastEpisode).order_by(PodcastEpisode.created_at.desc())
    ).all()
    return [
        EpisodeOut(
            id=ep.id,
            youtube_url=ep.youtube_url,
            video_title=ep.video_title,
            digest_length_mins=ep.digest_length_mins,
            format=ep.format,
            duration_secs=ep.duration_secs,
            created_at=ep.created_at.isoformat(),
        )
        for ep in episodes
    ]


@router.delete("/episodes/{episode_id}", status_code=204)
def delete_episode(episode_id: int, db: Session = Depends(get_db)):
    """Delete episode DB row and MP3 file from disk."""
    episode = db.get(PodcastEpisode, episode_id)
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    audio_path = Path(episode.audio_path)
    try:
        if audio_path.exists():
            audio_path.unlink()
    except OSError:
        pass  # best-effort file deletion — DB row removed regardless

    db.delete(episode)
    db.commit()


@router.get("/episodes/{episode_id}/download")
def download_episode(episode_id: int, db: Session = Depends(get_db)):
    """Stream the MP3 file for the given episode."""
    episode = db.get(PodcastEpisode, episode_id)
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    audio_path = Path(episode.audio_path)
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found on disk")

    filename = f"podcast-{episode_id}.mp3"
    return FileResponse(
        path=str(audio_path),
        media_type="audio/mpeg",
        filename=filename,
    )
