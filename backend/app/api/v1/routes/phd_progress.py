"""One private, shared archive. No identity records or free-form case data."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import CheckConstraint, String, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db

Stage = Literal["prepare", "talk", "collaborate", "confirm", "coordinate", "apply", "external", "review"]
State = Literal["todo", "doing", "done", "skip"]
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
NO_CACHE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}
router = APIRouter(prefix="/phd-progress", tags=["phd-progress"], include_in_schema=False)


class PhdProgressRecord(Base):
    __tablename__ = "phd_progress_records"
    __table_args__ = (
        CheckConstraint("stage IN ('prepare','talk','collaborate','confirm','coordinate','apply','external','review')"),
        CheckConstraint("status IN ('todo','doing','done','skip')"),
    )
    stage: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(8))
    updated_at: Mapped[str] = mapped_column(String(40))


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: State


class StageProgress(BaseModel):
    stage: Stage
    status: State
    updated_at: str


class ProgressArchive(BaseModel):
    entries: list[StageProgress]


def private_archive(response: Response, authorization: str | None = Header(default=None)) -> None:
    for name, value in NO_CACHE.items():
        response.headers[name] = value
    configured = get_settings().phd_progress_access_token.get_secret_value()
    if not TOKEN.fullmatch(configured):
        raise HTTPException(503, "Archive not configured", headers=NO_CACHE)
    scheme, _, key = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not TOKEN.fullmatch(key) or not compare_digest(key, configured):
        raise HTTPException(401, "Archive access required", headers=NO_CACHE)


@router.get("", dependencies=[Depends(private_archive)])
def get_progress(db: Session = Depends(get_db)) -> ProgressArchive:
    records = db.scalars(select(PhdProgressRecord).order_by(PhdProgressRecord.stage))
    return ProgressArchive(entries=[
        StageProgress(stage=row.stage, status=row.status, updated_at=row.updated_at)
        for row in records
    ])


@router.put("/{stage}", dependencies=[Depends(private_archive)])
def update_progress(stage: Stage, change: StatusChange, db: Session = Depends(get_db)) -> StageProgress:
    entry = StageProgress(stage=stage, status=change.status, updated_at=datetime.now(timezone.utc).isoformat())
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    statement = insert(PhdProgressRecord).values(**entry.model_dump())
    db.execute(statement.on_conflict_do_update(
        index_elements=[PhdProgressRecord.stage],
        set_={"status": statement.excluded.status, "updated_at": statement.excluded.updated_at},
    ))
    db.commit()
    return entry
