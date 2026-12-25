"""Progress, cancel and retry for the 造 tools' background jobs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.entities import ToolkitJob
from app.services import toolkit_jobs

router = APIRouter(prefix="/toolkit-jobs", tags=["toolkit-jobs"])


def _get(db: Session, job_id: int) -> ToolkitJob:
    job = db.get(ToolkitJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job


@router.get("")
def list_jobs(tool: str, db: Session = Depends(get_db)):
    """The tool's unfinished jobs plus its latest finished one, newest first."""
    rows = db.scalars(
        select(ToolkitJob).where(ToolkitJob.tool == tool).order_by(ToolkitJob.id.desc()).limit(10)
    ).all()
    active = [j for j in rows if j.status in toolkit_jobs.ACTIVE]
    finished = [j for j in rows if j.status not in toolkit_jobs.ACTIVE][:1]
    return [toolkit_jobs.to_out(j) for j in sorted(active + finished, key=lambda j: -j.id)]


@router.get("/{job_id}")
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
