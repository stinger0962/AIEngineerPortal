"""录 Scribe as a background job: the video's timed transcript, saved to the list."""
from __future__ import annotations

from app.models.entities import ScribeTranscript
from app.services.speech_text import to_paragraphs
from app.services.toolkit_jobs import JobContext
from app.services.transcript_service import get_transcript


def run(ctx: JobContext) -> int:
    url = ctx.params["youtube_url"]
    video = get_transcript(ctx, url)
    text = "\n\n".join(p["text"] for p in to_paragraphs(video["cues"]))
    ctx.check()
    with ctx.session_factory() as db:
        item = ScribeTranscript(
            youtube_url=url, title=video["title"] or "YouTube 视频", transcript=text, char_count=len(text),
            cues=video["cues"], source=video["source"],
        )
        db.add(item)
        db.commit()
        return item.id
