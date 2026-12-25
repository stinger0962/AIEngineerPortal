"""Once a day, check that YouTube downloads still work, and email the owner when they
don't. YouTube breaks downloaders every few months; this finds out before the user does.

It downloads one tiny public video (about 0.5 MB) with the real code and proxy.
"""
from __future__ import annotations

import logging
import tempfile
import threading
from datetime import date, datetime, timedelta
from typing import Dict, Optional

from app.core.config import Settings
from app.db.session import SessionLocal
from app.models.entities import ToolkitHealth

logger = logging.getLogger(__name__)

_VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"  # 19 s, online since 2005
_EVERY = timedelta(hours=24)
_FIRST_S = 300    # soon after a start: on a day with many releases a long wait never ends
_POLL_S = 1800
_FAILURES_BEFORE_MAIL = 2


def check_download() -> None:
    """Raise if the test video can't be downloaded the way 配 Dub does it, retries and
    changes of exit IP included."""
    from app.services.dub_service import download_video

    with tempfile.TemporaryDirectory() as tmp:
        download_video(_VIDEO, tmp)


def run_once(settings: Settings, session_factory=None) -> Dict:
    """Check now, remember the result, and mail the owner on the second failure in a row."""
    from app.services.toolkit_jobs import redact

    error: Optional[str] = None
    try:
        check_download()
    except Exception as exc:  # noqa: BLE001 — any failure is the finding
        cause = exc.__cause__ or exc  # the raw reason, not the sentence written for the page
        error = redact(f"{type(cause).__name__}: {cause}")[:500]
        logger.warning("youtube download check failed: %s", error)
    with (session_factory or SessionLocal)() as db:
        row = db.get(ToolkitHealth, "youtube_download") or ToolkitHealth(name="youtube_download", failures=0, reported=False)
        row.checked_at = datetime.utcnow()
        row.failures = row.failures + 1 if error else 0
        row.error = error
        if error is None:
            row.reported = False
        db.add(row)
        db.commit()
        failures = row.failures
        if failures >= _FAILURES_BEFORE_MAIL and not row.reported:
            _mail(settings, error or "")  # if this fails, tomorrow's check tries again
            row.reported = True
            db.commit()
    return {"ok": error is None, "failures": failures}


def _mail(settings: Settings, error: str) -> None:
    from app.services.sentiment import mailer

    if not (settings.sentiment_owner_email and mailer.is_configured(settings)):
        return
    text = (
        "连续两天没能从 YouTube 下载测试视频，配音和文字稿多半也用不了。\n"
        "通常把 backend/requirements.txt 里的 yt-dlp 升到最新版就好。\n"
        f"错误：{error}"
    )
    mailer.send(settings, {
        "from": settings.sentiment_mail_from, "to": [settings.sentiment_owner_email],
        "subject": "[蒸馏所] YouTube 下载坏了", "text": text,
    }, key=f"youtube-download-{date.today()}")


def _due(session_factory=None) -> bool:
    with (session_factory or SessionLocal)() as db:
        row = db.get(ToolkitHealth, "youtube_download")
        return row is None or row.checked_at is None or datetime.utcnow() - row.checked_at >= _EVERY


def _loop(settings: Settings, stop: threading.Event) -> None:
    wait = _FIRST_S
    while not stop.wait(wait):
        wait = _POLL_S
        try:
            if _due():
                run_once(settings)
        except Exception:  # noqa: BLE001 — e.g. the database is briefly away
            logger.exception("youtube download check could not run")


_stop: Optional[threading.Event] = None


def start(settings: Settings) -> None:
    global _stop
    if settings.app_env != "production" or _stop is not None:
        return
    _stop = threading.Event()
    threading.Thread(target=_loop, args=(settings, _stop), name="youtube-check", daemon=True).start()


def stop() -> None:
    global _stop
    if _stop is not None:
        _stop.set()
        _stop = None
