"""录 Scribe routes: start a job + list + delete + download."""
from __future__ import annotations

from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.routes.toolkit_jobs import start_job
from app.db.session import get_db
from app.models.entities import ScribeTranscript
from app.services.speech_text import to_paragraphs, to_subtitles
from app.services.toolkit_jobs import to_out
from app.services.transcript_service import forget_transcript
from app.services.youtube_url import normalize_youtube_url

router = APIRouter(prefix="/scribe", tags=["scribe"])


class ScribeRequest(BaseModel):
    youtube_url: str


class ScribeOut(BaseModel):
    id: int
    youtube_url: str
    title: str
    transcript: str
    char_count: int
    paragraphs: Optional[List[Dict]]  # [{start, text}]; null for old rows without timing
    source: Optional[str]
    created_at: str


def _to_out(s: ScribeTranscript) -> dict:
    return {
        "id": s.id,
        "youtube_url": s.youtube_url,
        "title": s.title,
        "transcript": s.transcript,
        "char_count": s.char_count,
        "paragraphs": to_paragraphs(s.cues) if s.cues else None,
        "source": s.source,
        "created_at": s.created_at.isoformat(),
    }


@router.post("/generate", status_code=202)
def generate(payload: ScribeRequest, db: Session = Depends(get_db)):
    """Start transcribing in the background; the page follows /toolkit-jobs."""
    youtube_url = normalize_youtube_url(payload.youtube_url)
    if youtube_url is None:
        raise HTTPException(status_code=422, detail="请输入有效的 YouTube 链接")
    return to_out(start_job(db, "scribe", {"youtube_url": youtube_url}))


@router.get("/list", response_model=List[ScribeOut])
def list_items(db: Session = Depends(get_db)):
    rows = db.scalars(select(ScribeTranscript).order_by(ScribeTranscript.created_at.desc())).all()
    return [ScribeOut(**_to_out(s)) for s in rows]


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    s = db.get(ScribeTranscript, item_id)
    if not s:
        raise HTTPException(status_code=404, detail="Transcript not found")
    forget_transcript(db, s.youtube_url)
    db.delete(s)
    db.commit()


@router.get("/{item_id}/download")
def download_item(item_id: int, format: Literal["txt", "srt"] = "txt", db: Session = Depends(get_db)):
    s = db.get(ScribeTranscript, item_id)
    if not s:
        raise HTTPException(status_code=404, detail="Transcript not found")
    if format == "srt" and not s.cues:
        raise HTTPException(status_code=404, detail="这份文字稿没有时间点，重新生成一次就有了。")
    return PlainTextResponse(
        to_subtitles(s.cues) if format == "srt" else s.transcript,
        headers={"Content-Disposition": f'attachment; filename="scribe-{item_id}.{format}"'},
    )
