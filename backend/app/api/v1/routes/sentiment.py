"""A 股情绪监控：页面数据与邮件订阅。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import SentimentSnapshot
from app.services.sentiment import mailer, subscriptions

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sentiment", tags=["sentiment"])


class SubscribeIn(BaseModel):
    email: str = Field(max_length=254)


class TokenIn(BaseModel):
    token: str = Field(max_length=64)


@router.get("/snapshot")
def snapshot(response: Response, db: Session = Depends(get_db)):
    row = db.get(SentimentSnapshot, "latest")
    if row is None:
        raise HTTPException(503, "数据尚未就绪")
    response.headers["Cache-Control"] = "public, max-age=300"
    return {**row.payload_json, "updated_at": row.updated_at.isoformat() + "Z",
            "subscribe_enabled": mailer.is_configured(get_settings())}


@router.post("/subscribe", status_code=202)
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
