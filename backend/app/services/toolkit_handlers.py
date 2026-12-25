"""Which function does the work for each background tool."""
from __future__ import annotations

from app.services import dub_job, toolkit_jobs


def register_all() -> None:
    toolkit_jobs.register("dub", dub_job.run)
