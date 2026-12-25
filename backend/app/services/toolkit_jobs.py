"""Background jobs for the 造 tools (配 Dub and friends).

A job is a row in ``toolkit_jobs`` plus a work folder on the persistent volume.
Handlers keep their intermediate results in that folder, so after a deploy or a
retry they continue instead of paying for the same work again.

There is one uvicorn process on one small server, so the runner is deliberately
plain: one thread per lane, one job at a time in each. Dubs take many minutes and
get their own lane, so they never hold up a quick summary.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.models.entities import ToolkitJob

logger = logging.getLogger(__name__)

WORK_DIR = Path(os.getenv("TOOLKIT_WORK_DIR", "/data/dub_videos/work"))
ACTIVE = ("queued", "running")
WAITING = ("failed", "review")     # kept, with their files, until the user decides
MAX_ACTIVE_PER_TOOL = 3
MAX_ATTEMPTS = 3            # a job that keeps dying with the server stops here
KEEP_WAITING_DAYS = 7       # how long the user has to decide
KEEP_ROWS_DAYS = 90
_IDLE_POLL_S = 5.0
_CLEAN_STOP = "stopped-cleanly"

HEAVY_TOOLS = ("dub",)


class JobCancelled(Exception):
    """The user cancelled the job."""


class JobInterrupted(Exception):
    """The server is shutting down; the job continues after the restart."""


class JobPaused(Exception):
    """The job waits for the user (status "review") and continues with resume()."""


class QueueFull(Exception):
    """Too many unfinished jobs for this tool."""


Handler = Callable[["JobContext"], int]
_handlers: Dict[str, Handler] = {}
_stop = threading.Event()
_wake: Dict[str, threading.Event] = {"heavy": threading.Event(), "light": threading.Event()}
_threads: List[threading.Thread] = []


def stopping() -> bool:
    """True once the server is shutting down."""
    return _stop.is_set()


def register(tool: str, handler: Handler) -> None:
    _handlers[tool] = handler


def _lane(tool: str) -> str:
    return "heavy" if tool in HEAVY_TOOLS else "light"


# ---------------------------------------------------------------- errors

_SECRET_RES = (
    (re.compile(r"://[^/@\s]+@"), "://***@"),
    (re.compile(r"(?i)(groupid=)[^&\s'\"]+"), r"\1***"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-*]+"), "sk-***"),
    (re.compile(r"(?i)(bearer\s+)\S+"), r"\1***"),
)


def redact(text: str) -> str:
    """Job details are visible in the page, so credentials must never reach them."""
    for pattern, repl in _SECRET_RES:
        text = pattern.sub(repl, text)
    return text


def describe_error(exc: BaseException) -> str:
    """A message the user can act on. ValueErrors are already written for them."""
    if isinstance(exc, ValueError):
        return redact(str(exc)) or "生成失败，请重试。"
    raw = str(exc).lower()
    provider = {"anthropic": "Anthropic", "openai": "OpenAI"}.get(type(exc).__module__.split(".")[0])
    if provider:
        if "credit balance" in raw or "insufficient_quota" in raw or "billing" in raw:
            return f"{provider} 账户余额不足，充值后点“重试”即可接着做。"
        if "authentication" in raw or "api key" in raw or "401" in raw:
            return f"{provider} 密钥无效，需要在服务器上更新。"
        return f"{provider} 暂时没有响应，请过几分钟点“重试”。"
    return "生成失败，请点“重试”。"


# ---------------------------------------------------------------- job API

def to_out(job: ToolkitJob) -> Dict[str, Any]:
    return {
        "id": job.id,
        "tool": job.tool,
        "status": job.status,
        "stage": job.stage,
        "message": job.message,
        "progress_done": job.progress_done,
        "progress_total": job.progress_total,
        "cancel_requested": job.cancel_requested,
        "source": job.params.get("title") or job.params.get("youtube_url") or "",
        "timings": job.timings or {},
        "result_id": job.result_id,
        "error": job.error,
        "detail": job.detail,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
    }


def _identity(params: Dict[str, Any]) -> Dict[str, Any]:
    """What makes two requests the same. An upload arrives in a new folder every time,
    so it is recognised by its content hash instead."""
    return {k: v for k, v in params.items() if k != "upload"}


def enqueue(db, tool: str, params: Dict[str, Any]) -> ToolkitJob:
    """Queue a job. Submitting the same thing twice never pays twice: an unfinished job
    is returned as it is, and a failed one continues where it stopped."""
    active = db.scalars(
        select(ToolkitJob).where(ToolkitJob.tool == tool, ToolkitJob.status.in_(ACTIVE))
    ).all()
    for job in active:
        if _identity(job.params) == _identity(params) and not job.cancel_requested:
            return job
    if len(active) >= MAX_ACTIVE_PER_TOOL:
        raise QueueFull(f"已经有 {len(active)} 个任务在排队，请等前面的做完。")
    for job in visible_jobs(db, tool):
        if job.status in WAITING and _identity(job.params) == _identity(params):
            return retry(db, job) if job.status == "failed" else job
    job = ToolkitJob(tool=tool, params=params, status="queued", message="排队中")
    db.add(job)
    db.commit()
    db.refresh(job)
    _wake[_lane(tool)].set()
    return job


def visible_jobs(db, tool: str) -> List[ToolkitJob]:
    """Unfinished jobs and every one waiting for the user, newest first."""
    recent = datetime.utcnow() - timedelta(days=KEEP_WAITING_DAYS)
    return list(db.scalars(
        select(ToolkitJob).where(
            ToolkitJob.tool == tool,
            ToolkitJob.status.in_(ACTIVE) | (ToolkitJob.status.in_(WAITING) & (ToolkitJob.updated_at > recent)),
        ).order_by(ToolkitJob.id.desc())
    ).all())


def cancel(db, job: ToolkitJob) -> ToolkitJob:
    """Stop a job; on a waiting one, give up on it and free its files."""
    if job.status == "queued" or job.status in WAITING:
        job.status, job.message = "cancelled", "已取消"
        db.commit()
        _discard_files(job.id, job.params)
    elif job.status == "running":
        job.cancel_requested = True
        db.commit()
    return job


def retry(db, job: ToolkitJob) -> ToolkitJob:
    """Queue a failed or paused job again; its finished steps are reused."""
    if job.status not in WAITING:
        raise ValueError("这个任务不需要重试。")
    job.status, job.message = "queued", "排队中"
    job.error = job.detail = None
    job.attempts = 0
    job.cancel_requested = False
    db.commit()
    db.refresh(job)
    _wake[_lane(job.tool)].set()
    return job


def work_dir(job_id: int) -> Path:
    return WORK_DIR / str(job_id)


def _file_dirs(job_id: int, params: Dict[str, Any]) -> List[Path]:
    """A job's own folder, plus the folder its upload arrived in ("folder/file")."""
    dirs = [work_dir(job_id)]
    if params.get("upload"):
        dirs.append(WORK_DIR / Path(params["upload"]).parts[0])
    return dirs


def _discard_files(job_id: int, params: Dict[str, Any]) -> None:
    for path in _file_dirs(job_id, params):
        shutil.rmtree(path, ignore_errors=True)


# ---------------------------------------------------------------- execution

class JobContext:
    """What a handler gets: its parameters, a work folder and progress reporting."""

    def __init__(self, job_id: int, tool: str, params: Dict[str, Any], session_factory=None):
        self.job_id = job_id
        self.tool = tool
        self.params = params
        self.session_factory = session_factory or SessionLocal
        self.workdir = work_dir(job_id)
        self._stage = ""
        self._stage_started = time.monotonic()
        self._last_write = 0.0
        self.timings: Dict[str, int] = {}

    def check(self) -> None:
        """Raise if the job should stop. Handlers call this between steps."""
        if _stop.is_set():
            raise JobInterrupted()
        try:
            with self.session_factory() as db:
                cancelled = db.scalar(select(ToolkitJob.cancel_requested).where(ToolkitJob.id == self.job_id))
        except SQLAlchemyError:  # a database hiccup must not throw away a long job
            logger.warning("toolkit job %s: could not check for a cancel", self.job_id)
            return
        if cancelled:
            raise JobCancelled()

    def report(self, stage: str, message: str, done: Optional[int] = None, total: Optional[int] = None) -> None:
        """Show progress, then stop here if the job was cancelled. Frequent updates
        within one stage are written at most once a second."""
        now = time.monotonic()
        same_stage = stage == self._stage
        finished = done is not None and done == total
        if same_stage and not finished and now - self._last_write < 1.0:
            return
        if not same_stage:
            self._close_stage(now)
            self._stage, self._stage_started = stage, now
        self._last_write = now
        try:
            self._update(stage=stage, message=message, progress_done=done, progress_total=total,
                         timings=dict(self.timings))
        except SQLAlchemyError:
            logger.warning("toolkit job %s: could not save progress", self.job_id)
        self.check()

    def step(self, name: str, make: Callable[[], Any]) -> Any:
        """Run one step and keep its JSON result, or return the kept result. This is
        what lets a restart or a retry skip finished (paid) work."""
        path = self.workdir / f"{name}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        value = make()
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return value

    def forget(self, name: str) -> None:
        """Drop a kept step, so that a retry does it again."""
        (self.workdir / f"{name}.json").unlink(missing_ok=True)

    def _close_stage(self, now: float) -> None:
        if self._stage:
            self.timings[self._stage] = round(now - self._stage_started)

    def finish_timings(self) -> Dict[str, int]:
        self._close_stage(time.monotonic())
        return dict(self.timings)

    def _update(self, **fields: Any) -> None:
        with self.session_factory() as db:
            job = db.get(ToolkitJob, self.job_id)
            if job is not None:
                for key, value in fields.items():
                    setattr(job, key, value)
                db.commit()


def run_job(job_id: int, session_factory=None) -> None:
    """Run one queued job to an end state. Never raises."""
    factory = session_factory or SessionLocal
    with factory() as db:
        job = db.get(ToolkitJob, job_id)
        if job is None or job.status != "queued":
            return
        job.status = "running"
        job.message = "准备中"
        job.attempts += 1
        db.commit()
        ctx = JobContext(job.id, job.tool, dict(job.params), factory)

    outcome: Dict[str, Any]
    try:
        ctx.workdir.mkdir(parents=True, exist_ok=True)
        result_id = _handlers[ctx.tool](ctx)
        outcome = {"status": "done", "result_id": result_id, "message": "已完成"}
    except JobInterrupted:
        # The database may already be gone (a deploy stops it first), so the note that
        # this was a clean stop goes into the work folder; recover() reads it.
        (ctx.workdir / _CLEAN_STOP).touch()
        return
    except JobPaused as exc:
        outcome = {"status": "review", "message": str(exc)}
    except JobCancelled:
        outcome = {"status": "cancelled", "message": "已取消"}
    except Exception as exc:  # noqa: BLE001 — the job row is where failures are reported
        logger.exception("toolkit job %s (%s) failed", job_id, ctx.tool)
        cause = exc.__cause__ or exc
        outcome = {
            "status": "failed", "message": "失败", "error": describe_error(exc),
            "detail": redact(f"{type(cause).__name__}: {cause}")[:600],
        }
    outcome["timings"] = ctx.finish_timings()
    for delay in (1, 5, 0):  # the result must reach the row, or the page waits forever
        try:
            ctx._update(**outcome)
            break
        except Exception:  # noqa: BLE001
            logger.exception("toolkit job %s: could not save the outcome", job_id)
            time.sleep(delay)
    logger.info("toolkit job %s (%s) %s timings=%s", job_id, ctx.tool, outcome["status"], ctx.timings)
    if outcome["status"] not in WAITING:
        _discard_files(job_id, ctx.params)


def _resume(job: ToolkitJob) -> None:
    """Decide what happens to a "running" job that no thread is working on."""
    clean_stop = work_dir(job.id) / _CLEAN_STOP
    if clean_stop.exists():
        clean_stop.unlink()
        job.attempts = max(job.attempts - 1, 0)
    if job.cancel_requested:
        job.status, job.message = "cancelled", "已取消"
    elif job.attempts >= MAX_ATTEMPTS:
        job.status, job.message = "failed", "失败"
        job.error = "服务器多次中断，任务没有做完。点“重试”会接着做。"
    else:
        job.status, job.message = "queued", "服务器刚更新过，马上继续"


def recover(session_factory=None) -> None:
    """After a restart: put interrupted jobs back in the queue and drop stale files."""
    factory = session_factory or SessionLocal
    now = datetime.utcnow()
    with factory() as db:
        for job in db.scalars(select(ToolkitJob).where(ToolkitJob.status == "running")).all():
            _resume(job)
        for job in db.scalars(select(ToolkitJob).where(
            ToolkitJob.status.not_in(ACTIVE), ToolkitJob.created_at < now - timedelta(days=KEEP_ROWS_DAYS)
        )).all():
            db.delete(job)
        db.commit()
        keep = {
            path.name for job in db.scalars(select(ToolkitJob)).all()
            for path in _file_dirs(job.id, job.params)
            if job.status in ACTIVE
            or (job.status in WAITING and job.updated_at > now - timedelta(days=KEEP_WAITING_DAYS))
        }
    if WORK_DIR.exists():
        for path in WORK_DIR.iterdir():
            if path.name not in keep:
                shutil.rmtree(path, ignore_errors=True)


def _next_job_id(lane: str) -> Optional[int]:
    """The oldest queued job. Each lane runs one job at a time, so a "running" row seen
    here lost its thread (its outcome couldn't be saved) and is picked up again."""
    with SessionLocal() as db:
        for job in db.scalars(select(ToolkitJob).where(ToolkitJob.status == "running")).all():
            if _lane(job.tool) == lane:
                _resume(job)
        db.commit()
        jobs = db.execute(
            select(ToolkitJob.id, ToolkitJob.tool).where(ToolkitJob.status == "queued").order_by(ToolkitJob.id)
        ).all()
    return next((job_id for job_id, tool in jobs if _lane(tool) == lane and tool in _handlers), None)


def _loop(lane: str) -> None:
    while not _stop.is_set():
        _wake[lane].clear()
        try:
            job_id = _next_job_id(lane)
            if job_id is not None:
                run_job(job_id)
                continue
        except Exception:  # noqa: BLE001 — e.g. the database is briefly away
            logger.exception("toolkit job loop (%s) error", lane)
        _wake[lane].wait(_IDLE_POLL_S)


def start() -> None:
    """Called once from the app's lifespan."""
    if _threads:
        return
    _stop.clear()
    try:
        recover()
    except Exception:  # noqa: BLE001 — the rest of the site must still start
        logger.exception("toolkit job recovery failed")
    for lane in _wake:
        thread = threading.Thread(target=_loop, args=(lane,), name=f"toolkit-{lane}", daemon=True)
        thread.start()
        _threads.append(thread)


def stop(timeout: float = 5.0) -> None:
    _stop.set()
    for event in _wake.values():
        event.set()
    deadline = time.monotonic() + timeout
    for thread in _threads:
        thread.join(max(deadline - time.monotonic(), 0))
    _threads.clear()
