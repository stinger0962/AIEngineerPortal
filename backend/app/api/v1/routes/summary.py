"""织 Loom routes: start a job + list + delete."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.routes.toolkit_jobs import start_job
from app.db.session import get_db
from app.models.entities import Summary
from app.services.ingestion_service import MIN_CONTENT_CHARS, require_enough
from app.services.toolkit_jobs import to_out
from app.services.youtube_url import normalize_youtube_url, shared_links

router = APIRouter(prefix="/summary", tags=["summary"])

VALID_SOURCE_TYPES = {"text", "web", "youtube"}
VALID_OUTPUT_TYPES = {"summary", "mindmap"}


class SummaryRequest(BaseModel):
    source_type: str
    value: str
    output_type: str = "summary"  # summary | mindmap


class Section(BaseModel):
    heading: str
    points: List[str]


class SummaryOut(BaseModel):
    id: int
    source_type: str
    source_url: Optional[str]
    title: str
    tldr: str
    sections: List[Section]
    char_count: int
    created_at: str
    output_type: str
    mindmap_md: Optional[str]


def _sections_for(s: Summary) -> list:
    if s.sections:
        return s.sections
    legacy = []
    if s.key_points:
        legacy.append({"heading": "关键要点", "points": s.key_points})
    if s.takeaways:
        legacy.append({"heading": "核心收获", "points": s.takeaways})
    return legacy


def _to_out(s: Summary) -> dict:
    return {
        "id": s.id,
        "source_type": s.source_type,
        "source_url": s.source_url,
        "title": s.title,
        "tldr": s.tldr,
        "sections": _sections_for(s),
        "char_count": s.char_count,
        "created_at": s.created_at.isoformat(),
        "output_type": s.output_type,
        "mindmap_md": s.mindmap_md,
    }


def _what_to_read(source_type: str, value: str) -> Tuple[str, str]:
    """(source type, text or link). Goes by what was pasted rather than by the button:
    apps share "标题 https://…", and a link easily lands under 文本."""
    if source_type == "youtube":
        video = normalize_youtube_url(value)
        if not video:
            raise ValueError("请输入有效的 YouTube 链接")
        return "youtube", video

    links = shared_links(value)
    around = value
    for link in links:
        around = around.replace(link, "")
    # A few words around a link are its title; more than that is the text itself.
    is_text = len(value) >= MIN_CONTENT_CHARS and len(around.strip()) >= (100 if source_type == "text" else MIN_CONTENT_CHARS)
    if is_text or (source_type == "text" and not links):
        require_enough(value)
        return "text", value
    if not links and re.fullmatch(r"[\w-]+(\.[\w-]+)+([/?#]\S*)?", value):
        links = [f"https://{value}"]
    if not links:
        raise ValueError("请输入有效的网页链接")
    video = normalize_youtube_url(links[0])
    return ("youtube", video) if video else ("web", links[0])


@router.post("/generate", status_code=202)
def generate(payload: SummaryRequest, db: Session = Depends(get_db)):
    """Start a summary or mind map in the background; the page follows /toolkit-jobs."""
    value = payload.value.strip()
    if payload.source_type not in VALID_SOURCE_TYPES:
        raise HTTPException(status_code=422, detail="Invalid source_type")
    if not value:
        raise HTTPException(status_code=422, detail="请先填内容")
    if payload.output_type not in VALID_OUTPUT_TYPES:
        raise HTTPException(status_code=422, detail="Invalid output_type")
    try:
        source_type, value = _what_to_read(payload.source_type, value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    title = value if source_type != "text" else f"{value[:30]}…"
    return to_out(start_job(db, "summary", {
        "source_type": source_type, "value": value, "output_type": payload.output_type, "title": title,
    }))


@router.get("/list", response_model=List[SummaryOut])
def list_summaries(db: Session = Depends(get_db)):
    rows = db.scalars(select(Summary).order_by(Summary.created_at.desc())).all()
    return [SummaryOut(**_to_out(s)) for s in rows]


@router.delete("/{summary_id}", status_code=204)
def delete_summary(summary_id: int, db: Session = Depends(get_db)):
    s = db.get(Summary, summary_id)
    if not s:
        raise HTTPException(status_code=404, detail="Summary not found")
    db.delete(s)
    db.commit()
