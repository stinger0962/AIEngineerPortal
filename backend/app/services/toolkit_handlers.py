"""Which function does the work for each background tool."""
from __future__ import annotations

from app.services import dub_job, podcast_job, scribe_job, summary_job, toolkit_jobs


def register_all() -> None:
    toolkit_jobs.register("dub", dub_job.run)
    toolkit_jobs.register("podcast", podcast_job.run)
    toolkit_jobs.register("summary", summary_job.run)
    toolkit_jobs.register("scribe", scribe_job.run)
