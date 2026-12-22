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
from app.services.sentiment import alerts, mailer, subscriptions, update

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sentiment", tags=["sentiment"])


# X-Real-IP 由 Caddy 写入，访客无法伪造。单进程内的按 IP 限流，防止一个来源占满全站确认信额度
IP_LIMIT, IP_WINDOW = 5, 3600
_recent: dict[str, list[float]] = {}


def limit_by_ip(request: Request) -> None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    now = time.monotonic()
    for key in [k for k, v in _recent.items() if now - v[-1] > IP_WINDOW]:
        del _recent[key]
    hits = [t for t in _recent.get(ip, []) if now - t < IP_WINDOW]
    if len(hits) >= IP_LIMIT:
        raise HTTPException(429, "请求过多，请稍后再试")
    _recent[ip] = [*hits, now]


class SubscribeIn(BaseModel):
    email: str = Field(max_length=254)


class TokenIn(BaseModel):
    token: str = Field(max_length=64)


@router.get("/snapshot")
def snapshot(response: Response, db: Session = Depends(get_db)):
    row = db.get(SentimentSnapshot, "latest")
    if row is None:
        raise HTTPException(503, {"code": "loading", **update.progress(db)})
    response.headers["Cache-Control"] = "public, max-age=300"
    return {**row.payload_json, "updated_at": row.updated_at.isoformat() + "Z",
            "subscribe_enabled": mailer.is_configured(get_settings())}


@router.get("/alerts")
def recent_alerts(db: Session = Depends(get_db)):
    """供发信定时任务读取：近期触发的邮件成稿，以及数据日期，便于发现数据停更。"""
    row = db.get(SentimentSnapshot, "latest")
    return {"as_of": row.payload_json["as_of"] if row else None,
            "failed_sources": row.payload_json.get("failed_sources", []) if row else [],
            "alerts": alerts.recent(db, get_settings().sentiment_public_url)}


@router.post("/subscribe", status_code=202, dependencies=[Depends(limit_by_ip)])
def subscribe(payload: SubscribeIn, db: Session = Depends(get_db)):
    settings = get_settings()
    if not mailer.is_configured(settings):
        raise HTTPException(503, "邮件订阅尚未开放")
    try:
        subscriptions.request_subscription(db, settings, payload.email)
    except ValueError:
        raise HTTPException(422, "邮箱格式不正确")
    except subscriptions.RateLimited:
        raise HTTPException(429, "请求过多，请稍后再试")
    except Exception as exc:
        logger.warning("sentiment confirmation mail failed: %s", type(exc).__name__)
        raise HTTPException(502, "确认邮件发送失败，请稍后再试")
    return {"status": "ok"}


@router.post("/confirm")
def confirm(payload: TokenIn, db: Session = Depends(get_db)):
    if not subscriptions.confirm(db, payload.token):
        raise HTTPException(404, "链接无效或已过期")
    return {"status": "active"}


@router.post("/unsubscribe")
def unsubscribe(token: str = Query(max_length=64), db: Session = Depends(get_db)):
    if not subscriptions.unsubscribe(db, token):
        raise HTTPException(404, "链接无效")
    return {"status": "unsubscribed"}
