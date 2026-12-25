"""配 Dub routes: start a job (YouTube + upload) + list + delete + video."""
from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.entities import DubVideo
from app.services import dub_service, toolkit_jobs
from app.services.podcast_service import normalize_youtube_url

router = APIRouter(prefix="/dub", tags=["dub"])


class DubRequest(BaseModel):
    youtube_url: str
    voice_id: Optional[str] = None


class DubOut(BaseModel):
    id: int
    youtube_url: Optional[str]
    title: str
    voice_id: str
    duration_secs: Optional[int]
    notes: Optional[Dict]
    created_at: str


def _to_out(d: DubVideo) -> dict:
    return {
        "id": d.id,
        "youtube_url": d.youtube_url,
        "title": d.title,
        "voice_id": d.voice_id,
        "duration_secs": d.duration_secs,
        "notes": d.notes,
        "created_at": d.created_at.isoformat(),
    }


def _enqueue(db: Session, params: Dict):
    try:
        return toolkit_jobs.enqueue(db, "dub", params)
    except toolkit_jobs.QueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@router.post("/generate", status_code=202)
def generate(payload: DubRequest, db: Session = Depends(get_db)):
    """Start dubbing in the background; the page follows /toolkit-jobs/{id}."""
    youtube_url = normalize_youtube_url(payload.youtube_url)
    if youtube_url is None:
        raise HTTPException(status_code=422, detail="请输入有效的 YouTube 链接")
    return toolkit_jobs.to_out(_enqueue(db, {
        "youtube_url": youtube_url, "voice_id": payload.voice_id or "random",
    }))


@router.post("/generate-upload", status_code=202)
def generate_upload(
    file: UploadFile = File(...),
    voice_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Store the upload, check it, then dub it in the background."""
    name = Path(file.filename or "video.mp4")
    suffix = name.suffix.lower() if name.suffix[1:].isalnum() else ".mp4"
    incoming = toolkit_jobs.WORK_DIR / f"incoming-{uuid.uuid4().hex}"
    incoming.mkdir(parents=True)
    try:
        dest = incoming / f"upload{suffix}"
        size, digest = 0, hashlib.sha256()
        with open(dest, "wb") as fh:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > dub_service.MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=dub_service.TOO_BIG)
                fh.write(chunk)
                digest.update(chunk)
        try:
            dub_service.probe_local_duration(str(dest))
            dub_service.require_picture_and_sound(str(dest))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        upload = f"{incoming.name}/{dest.name}"
        job = _enqueue(db, {
            "upload": upload, "sha256": digest.hexdigest(), "title": name.stem or "上传视频",
            "voice_id": voice_id or "random",
        })
        if job.params["upload"] != upload:  # the same file again: that job is still unfinished
            shutil.rmtree(incoming, ignore_errors=True)
        return toolkit_jobs.to_out(job)
    except Exception:
        shutil.rmtree(incoming, ignore_errors=True)
        raise


@router.get("/list", response_model=List[DubOut])
def list_items(db: Session = Depends(get_db)):
    dub_service.purge_expired(db)
    rows = db.scalars(select(DubVideo).order_by(DubVideo.created_at.desc())).all()
    return [DubOut(**_to_out(d)) for d in rows]


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    d = db.get(DubVideo, item_id)
    if not d:
        raise HTTPException(status_code=404, detail="Dub not found")
    try:
        p = Path(d.video_path)
        if p.exists():
            p.unlink()
    except OSError:
        pass
    db.delete(d)
    db.commit()


@router.get("/{item_id}/video")
def get_video(item_id: int, db: Session = Depends(get_db)):
    d = db.get(DubVideo, item_id)
    if not d:
        raise HTTPException(status_code=404, detail="Dub not found")
    path = Path(d.video_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Video file missing")
    return FileResponse(path=str(path), media_type="video/mp4", filename=f"dub-{item_id}.mp4")
