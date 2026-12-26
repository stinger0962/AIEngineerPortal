"""Progress, cancel and retry for the 造 tools' background jobs."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.owner import is_owner, require_owner
from app.db.session import get_db
from app.models.entities import ToolkitHealth, ToolkitJob
from app.services import toolkit_jobs

router = APIRouter(prefix="/toolkit-jobs", tags=["toolkit-jobs"])


def start_job(db: Session, tool: str, params: Dict[str, Any]) -> ToolkitJob:
    """Queue a job for one of the tools' own routes."""
    try:
        return toolkit_jobs.enqueue(db, tool, params)
    except toolkit_jobs.QueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


def _get(db: Session, job_id: int) -> ToolkitJob:
    job = db.get(ToolkitJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job


@router.get("")
def list_jobs(tool: str, request: Request, db: Session = Depends(get_db)):
    """Unfinished work, with its sources and error messages, is the owner's business."""
    if not is_owner(request):
        return []
    return [toolkit_jobs.to_out(j) for j in toolkit_jobs.visible_jobs(db, tool)]


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """When the daily download check last ran and whether it worked."""
    row = db.get(ToolkitHealth, "youtube_download")
    return {
        "checked_at": row.checked_at.isoformat() if row and row.checked_at else None,
        "failures_in_a_row": row.failures if row else 0,
        "error": row.error if row else None,
    }


@router.get("/{job_id}", dependencies=[Depends(require_owner)])
def get_job(job_id: int, db: Session = Depends(get_db)):
    return toolkit_jobs.to_out(_get(db, job_id))


@router.post("/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    return toolkit_jobs.to_out(toolkit_jobs.cancel(db, _get(db, job_id)))


@router.post("/{job_id}/retry")
def retry_job(job_id: int, db: Session = Depends(get_db)):
    try:
        return toolkit_jobs.to_out(toolkit_jobs.retry(db, _get(db, job_id)))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
