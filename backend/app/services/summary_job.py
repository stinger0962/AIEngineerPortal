"""织 Loom as a background job: read the source, then summary or mind map."""
from __future__ import annotations

from app.core.config import get_settings
from app.models.entities import Summary
from app.services.ingestion_service import ingest, require_enough
from app.services.mindmap_service import generate_mindmap
from app.services.speech_text import clock, to_paragraphs
from app.services.summary_service import generate_summary
from app.services.toolkit_jobs import JobContext
from app.services.transcript_service import get_transcript, plain_text


def run(ctx: JobContext) -> int:
    settings = get_settings()
    p = ctx.params
    if p["source_type"] == "youtube":
        video = get_transcript(ctx, p["value"])
        title, text = video["title"], plain_text(video["cues"])
        timed = "\n".join(f"[{clock(p['start'])}] {p['text']}" for p in to_paragraphs(video["cues"]))
        require_enough(text)
    else:
        timed = None
        ctx.report("fetching", "读取内容")
        title, text = ctx.step("source", lambda: ingest(p["source_type"], p["value"]))

    fields = {"tldr": "", "sections": [], "mindmap_md": None}
    if p["output_type"] == "mindmap":
        ctx.report("mapping", "整理导图")
        result = ctx.step("result", lambda: generate_mindmap(text, settings.anthropic_api_key, settings.ai_model))
        fields["mindmap_md"] = result["markdown"]
        fallback = "思维导图"
    else:
        ctx.report("summarizing", "写摘要")
        result = ctx.step("result", lambda: generate_summary(
            timed or text, settings.anthropic_api_key, settings.ai_model, timed=timed is not None))
        fields.update(tldr=result["tldr"], sections=result["sections"])
        fallback = "未命名摘要"

    ctx.check()
    with ctx.session_factory() as db:
        item = Summary(
            source_type=p["source_type"],
            source_url=p["value"] if p["source_type"] in ("web", "youtube") else None,
            title=title or result["title"] or fallback,
            key_points=[], takeaways=[],
            output_type=p["output_type"], char_count=len(text), **fields,
        )
        db.add(item)
        db.commit()
        return item.id
