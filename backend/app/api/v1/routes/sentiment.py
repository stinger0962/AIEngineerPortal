"""A 股情绪监控：页面数据与邮件订阅。"""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import SentimentSnapshot
from app.services.sentiment import mailer, stats, subscriptions, update

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sentiment", tags=["sentiment"])


# X-Real-IP 由 Caddy 写入，访客无法伪造。单进程内的按 IP 限流，防止一个来源占满全站确认信额度
IP_LIMIT, IP_WINDOW = 5, 3600
_recent: dict[str, list[float]] = {}


def _limit(request: Request, limit: int, kind: str) -> None:
    ip = kind + (request.headers.get("x-real-ip") or (request.client.host if request.client else ""))
    now = time.monotonic()
    for key in [k for k, v in _recent.items() if now - v[-1] > IP_WINDOW]:
        del _recent[key]
    hits = [t for t in _recent.get(ip, []) if now - t < IP_WINDOW]
    if len(hits) >= limit:
        raise HTTPException(429, "请求过多，请稍后再试")
    _recent[ip] = [*hits, now]


def limit_by_ip(request: Request) -> None:
    _limit(request, IP_LIMIT, "")


class SubscribeIn(BaseModel):
    email: str = Field(max_length=254)
    weekly: bool = True
    source: str = Field(default="", max_length=200)


class VisitIn(BaseModel):
    source: str = Field(default="", max_length=200)


class TokenIn(BaseModel):
    token: str = Field(max_length=64)
    weekly: bool = False


@router.get("/snapshot")
def snapshot(response: Response, db: Session = Depends(get_db)):
    row = db.get(SentimentSnapshot, "latest")
    if row is None:
        raise HTTPException(503, {"code": "loading", **update.progress(db)})
    response.headers["Cache-Control"] = "public, max-age=300"
    record = db.get(SentimentSnapshot, "record")
    return {**row.payload_json, "live": record.payload_json["events"] if record else [], "updated_at": row.updated_at.isoformat() + "Z",
            "subscribe_enabled": mailer.is_configured(get_settings())}


@router.post("/subscribe", status_code=202, dependencies=[Depends(limit_by_ip)])
def subscribe(payload: SubscribeIn, db: Session = Depends(get_db)):
    settings = get_settings()
    if not mailer.is_configured(settings):
        raise HTTPException(503, "邮件订阅尚未开放")
    try:
        subscriptions.request_subscription(db, settings, payload.email,
                                           weekly=payload.weekly, source=stats.clean_source(payload.source))
    except ValueError:
        raise HTTPException(422, "邮箱格式不正确")
    except subscriptions.RateLimited:
        raise HTTPException(429, "请求过多，请稍后再试")
    except mailer.QuotaExceeded as exc:
        logger.error("sentiment mail quota exhausted: %s", exc)
        raise HTTPException(503, "今天订阅的人太多，确认邮件发不出去了，请明天再试")
    except Exception as exc:
        logger.warning("sentiment confirmation mail failed: %s", type(exc).__name__)
        raise HTTPException(502, "确认邮件发送失败，请稍后再试")
    return {"status": "ok"}


@router.post("/visit", status_code=204)
def visit(payload: VisitIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, 120, "visit ")  # 手机网络常有很多人共用一个 IP
    stats.count_visit(db, payload.source)


@router.post("/confirm")
def confirm(payload: TokenIn, db: Session = Depends(get_db)):
    if not subscriptions.confirm(db, payload.token, payload.weekly):
        raise HTTPException(404, "链接无效或已过期")
    return {"status": "active"}


@router.post("/unsubscribe")
def unsubscribe(token: str = Query(max_length=64), weekly_only: bool = False, db: Session = Depends(get_db)):
    status = subscriptions.unsubscribe(db, token, weekly_only)
    if status is None:
        raise HTTPException(404, "链接无效")
    return {"status": status}
