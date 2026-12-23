"""邮件订阅：先确认后生效，随时退订；提醒逐人去重并有限重试。"""
from __future__ import annotations

import logging
import re
import secrets
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import SentimentDelivery, SentimentEvent, SentimentSubscriber
from app.services.sentiment import mailer

logger = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
CONFIRM_COOLDOWN = timedelta(hours=24)  # 同一邮箱一天最多一封确认信
RETRY_AFTER_FAILURE = timedelta(minutes=10)
CONFIRM_HOURLY_CAP = 30  # 全站每小时确认信上限，防止被用来轰炸他人邮箱
MAX_ATTEMPTS = 3
WEEKLY = "weekly"  # 每周小结也记成一条 SentimentEvent，沿用同一套去重和重试
MAX_ALERT_AGE = timedelta(days=3)


class RateLimited(Exception):
    pass


def _just_mailed(sub: SentimentSubscriber, now: datetime) -> bool:
    return sub.confirm_sent_at is not None and now - sub.confirm_sent_at < CONFIRM_COOLDOWN


def request_subscription(db: Session, settings: Settings, email: str, now: datetime | None = None,
                         weekly: bool = True, source: str = "") -> None:
    """对外永远表现一致，不泄露某邮箱是否已订阅。"""
    now = now or datetime.utcnow()
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise ValueError("invalid email")
    sub = db.scalar(select(SentimentSubscriber).where(SentimentSubscriber.email == email))
    # 冷却只针对待确认的邮箱；退订过的人必然持有邮件里的链接，允许立刻重新订阅
    if sub and (sub.status == "active" or (sub.status == "pending" and _just_mailed(sub, now))):
        if sub.status == "pending" and sub.weekly != weekly:  # 确认之前改了主意，以最后一次为准
            sub.weekly = weekly
            db.commit()
        if sub.status == "pending" or sub.weekly or not weekly or _just_mailed(sub, now):
            return
        # 停过小结的人想重新收：表单谁都能填，所以仍要本人到邮箱里确认
    recent = db.scalar(select(func.count(SentimentSubscriber.id)).where(
        SentimentSubscriber.confirm_sent_at >= now - timedelta(hours=1))) or 0
    if recent >= CONFIRM_HOURLY_CAP:
        raise RateLimited
    if sub is None:
        sub = SentimentSubscriber(email=email, status="pending", token=secrets.token_urlsafe(32), source=source)
        db.add(sub)
    resume = sub.status == "active"
    if sub.status == "unsubscribed":  # 仍待确认时沿用旧链接，先前的邮件不失效
        sub.token = secrets.token_urlsafe(32)
    if not resume:
        sub.status, sub.weekly = "pending", weekly
    sub.confirm_sent_at = now
    try:
        db.commit()
    except IntegrityError:  # 同一邮箱并发提交
        db.rollback()
        return
    try:
        mailer.send(settings, mailer.confirmation(settings, email, sub.token, weekly, resume))
    except Exception:
        sub.confirm_sent_at = now - CONFIRM_COOLDOWN + RETRY_AFTER_FAILURE
        db.commit()
        raise


def confirm(db: Session, token: str, weekly: bool = False) -> bool:
    sub = db.scalar(select(SentimentSubscriber).where(SentimentSubscriber.token == token)) if token else None
    if sub is None or sub.status == "unsubscribed":
        return False
    if sub.status != "active":
        sub.status, sub.confirmed_at = "active", datetime.utcnow()
    if weekly:
        sub.weekly = True
    db.commit()
    return True


def unsubscribe(db: Session, token: str, weekly_only: bool = False) -> str | None:
    """返回退订后的状态；链接无效时返回 None。"""
    sub = db.scalar(select(SentimentSubscriber).where(SentimentSubscriber.token == token)) if token else None
    if sub is None:
        return None
    if weekly_only:
        sub.weekly = False
    elif sub.status != "unsubscribed":
        sub.status, sub.unsubscribed_at = "unsubscribed", datetime.utcnow()
    db.commit()
    return sub.status


def deliver_pending(db: Session, settings: Settings, now: datetime | None = None) -> dict[str, int]:
    """为近期事件向当时已确认的订阅者发信；失败留待下次，最多三次。"""
    now = now or datetime.utcnow()
    counts = {"sent": 0, "failed": 0}
    if not mailer.is_configured(settings):
        return counts
    events = db.scalars(select(SentimentEvent).where(SentimentEvent.created_at >= now - MAX_ALERT_AGE)
                        .order_by(SentimentEvent.signal_id == WEEKLY, SentimentEvent.id)).all()  # 额度不够时先发提醒
    for event in events:
        wanted = [SentimentSubscriber.status == "active", SentimentSubscriber.confirmed_at <= event.created_at]
        if event.signal_id == WEEKLY:
            wanted.append(SentimentSubscriber.weekly.is_(True))
        subs = db.scalars(select(SentimentSubscriber).where(*wanted)).all()
        for sub in subs:
            row = db.scalar(select(SentimentDelivery).where(
                SentimentDelivery.event_id == event.id, SentimentDelivery.subscriber_id == sub.id))
            if row and (row.status == "sent" or row.attempts >= MAX_ATTEMPTS):
                continue
            if row is None:
                row = SentimentDelivery(event_id=event.id, subscriber_id=sub.id, attempts=0)
                db.add(row)
            row.attempts += 1
            # 先记账为 sent 再发：进程中途崩溃时宁可漏发一封，也不重复打扰。
            row.status = "sent"
            db.commit()
            try:
                mailer.send(settings, mailer.alert(settings, sub.email, event.subject, event.body, event.day, sub.token, event.signal_id == WEEKLY),
                            key=f"sentiment-{event.id}-{sub.id}")
                counts["sent"] += 1
            except mailer.QuotaExceeded as exc:  # 不算这位订阅者失败，下次运行接着发
                logger.error("sentiment mail quota exhausted: %s", exc)
                row.status, row.attempts = "failed", row.attempts - 1
                db.commit()
                counts["failed"] += 1
                return counts
            except Exception as exc:
                logger.warning("sentiment alert delivery failed: %s", type(exc).__name__)
                row.status = "failed"
                db.commit()
                counts["failed"] += 1
    return counts
