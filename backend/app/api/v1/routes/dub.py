"""配 Dub routes: start a job (YouTube + upload) + list + delete + video."""
from __future__ import annotations

import hashlib
import secrets
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.routes.toolkit_jobs import start_job
from app.core.owner import is_owner, require_owner
from app.db.session import get_db
from app.models.entities import DubVideo, ToolkitJob
from app.services import dub_job, dub_service, toolkit_jobs
from app.services.speech_text import to_subtitles
from app.services.youtube_url import normalize_youtube_url

router = APIRouter(prefix="/dub", tags=["dub"])


class DubRequest(BaseModel):
    youtube_url: str
    voice_id: Optional[str] = None
    quality: Literal[480, 720] = 480
    review: bool = False  # stop after the script so it can be read and changed


class ScriptLines(BaseModel):
    lines: List[str]


class DubOut(BaseModel):
    id: int
    youtube_url: Optional[str]
    title: str
    duration_secs: Optional[int]
    notes: Optional[Dict]
    has_subtitles: bool
    days_left: int  # whole days until it is deleted
    share_token: Optional[str]  # only the owner sees it
    created_at: str


def _to_out(d: DubVideo, owner: bool) -> dict:
    return {
        "id": d.id,
        "youtube_url": d.youtube_url,
        "title": d.title,
        "duration_secs": d.duration_secs,
        "notes": d.notes,
        "has_subtitles": bool(d.cues),
        "days_left": max(0, (d.created_at + timedelta(days=dub_service.DUB_RETENTION_DAYS) - datetime.utcnow()).days),
        "share_token": d.share_token if owner else None,
        "created_at": d.created_at.isoformat(),
    }


@router.post("/generate", status_code=202)
def generate(payload: DubRequest, db: Session = Depends(get_db)):
    """Start dubbing in the background; the page follows /toolkit-jobs/{id}."""
    youtube_url = normalize_youtube_url(payload.youtube_url)
    if youtube_url is None:
        raise HTTPException(status_code=422, detail="请输入有效的 YouTube 链接")
    return toolkit_jobs.to_out(start_job(db, "dub", {
        "youtube_url": youtube_url, "voice_id": payload.voice_id or "random",
        "quality": payload.quality, "review": payload.review,
    }))


@router.post("/generate-upload", status_code=202)
def generate_upload(
    file: UploadFile = File(...),
    voice_id: Optional[str] = Form(None),
    review: bool = Form(False),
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
        job = start_job(db, "dub", {
            "upload": upload, "sha256": digest.hexdigest(), "title": name.stem or "上传视频",
            "voice_id": voice_id or "random", "review": review,
        })
        if job.params["upload"] != upload:  # the same file again: that job is still unfinished
            shutil.rmtree(incoming, ignore_errors=True)
        return toolkit_jobs.to_out(job)
    except Exception:
        shutil.rmtree(incoming, ignore_errors=True)
        raise


def _job_in_review(db: Session, job_id: int) -> ToolkitJob:
    job = db.get(ToolkitJob, job_id)
    if job is None or job.tool != "dub" or job.status != "review":
        raise HTTPException(status_code=404, detail="这份稿子已经不在等待确认了，请刷新页面。")
    return job


@router.get("/jobs/{job_id}/script", dependencies=[Depends(require_owner)])
def get_script(job_id: int, db: Session = Depends(get_db)):
    """The Chinese script of a job that waits for the user."""
    _job_in_review(db, job_id)
    script = dub_job.read_script(job_id)
    return {
        "lines": [{"start": u["start"], "source": u["source"], "zh": u["zh"], "limit": u["limit"]} for u in script],
        "estimated_usd": dub_job.estimate_usd([u["zh"] for u in script]),
    }


@router.post("/jobs/{job_id}/script")
def approve_script(job_id: int, payload: ScriptLines, db: Session = Depends(get_db)):
    """Save the edited script and go on with the voice."""
    job = _job_in_review(db, job_id)
    try:
        dub_job.approve_script(job_id, payload.lines)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return toolkit_jobs.to_out(toolkit_jobs.retry(db, job))


@router.get("/list", response_model=List[DubOut])
def list_items(request: Request, db: Session = Depends(get_db)):
    dub_service.purge_expired(db)
    rows = db.scalars(select(DubVideo).order_by(DubVideo.created_at.desc())).all()
    owner = is_owner(request)
    return [DubOut(**_to_out(d, owner)) for d in rows]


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


def _existing(db: Session, item_id: int) -> DubVideo:
    d = db.get(DubVideo, item_id)
    if not d:
        raise HTTPException(status_code=404, detail="这个视频已经不在了，请刷新页面。")
    return d


@router.post("/{item_id}/share")
def share(item_id: int, db: Session = Depends(get_db)):
    """Let anyone who has the link watch this one video (see routes/shared.py). Asking
    again gives the same link."""
    d = _existing(db, item_id)
    if not d.share_token:
        d.share_token = secrets.token_urlsafe(16)
        db.commit()
    return {"share_token": d.share_token}


@router.delete("/{item_id}/share", status_code=204)
def unshare(item_id: int, db: Session = Depends(get_db)):
    """The old link stops working for good: sharing again makes a new one."""
    _existing(db, item_id).share_token = None
    db.commit()


@router.get("/{item_id}/video")
def get_video(item_id: int, db: Session = Depends(get_db)):
    path = Path(_existing(db, item_id).video_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Video file missing")
    return FileResponse(path=str(path), media_type="video/mp4", filename=f"dub-{item_id}.mp4")


@router.get("/{item_id}/subtitles")
def get_subtitles(item_id: int, format: Literal["srt", "vtt"] = "srt", db: Session = Depends(get_db)):
    d = db.get(DubVideo, item_id)
    if not d or not d.cues:
        raise HTTPException(status_code=404, detail="这个视频没有字幕")
    return PlainTextResponse(
        to_subtitles(d.cues, format, max_chars=26),
        media_type="text/vtt" if format == "vtt" else "application/x-subrip",
        headers={"Content-Disposition": f'{"inline" if format == "vtt" else "attachment"}; filename="dub-{item_id}.{format}"'},
    )
