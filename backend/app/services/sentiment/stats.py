"""访问计数，以及每周给站长的一封统计信。只存每天每个来源的次数。"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import (SentimentDelivery, SentimentSnapshot, SentimentSubscriber, SentimentVisit)
from app.services.sentiment import mailer

KEY = "owner_report"
BUILT_IN = ("direct", "wechat")
MAX_SOURCES = 200  # 每天最多记这么多种来源，其余并入 other，防止被乱填撑大


def clean_source(source: str) -> str:
    return re.sub(r"[^\w.-]", "", source.lower().removeprefix("www."))[:40] or "direct"


def beijing_today() -> date:
    return (datetime.utcnow() + timedelta(hours=8)).date()


def count_visit(db: Session, source: str, day: date | None = None) -> None:
    day, source = day or beijing_today(), clean_source(source)
    if db.get(SentimentVisit, (day, source)) is None:
        kinds = db.scalar(select(func.count()).select_from(SentimentVisit).where(SentimentVisit.day == day)) or 0
        source = source if kinds < MAX_SOURCES or source in BUILT_IN else "other"
        if db.get(SentimentVisit, (day, source)) is None:
            db.add(SentimentVisit(day=day, source=source, count=0))
            try:
                db.commit()
            except IntegrityError:  # 另一个请求刚建好同一行
                db.rollback()
    db.execute(update(SentimentVisit).where(SentimentVisit.day == day, SentimentVisit.source == source)
               .values(count=SentimentVisit.count + 1))
    db.commit()


def summary(db: Session, monday: date) -> list[str]:
    """monday 起七天（北京时间）的汇总。"""
    begin = datetime.combine(monday, datetime.min.time()) - timedelta(hours=8)
    end = begin + timedelta(days=7)

    def visits(start: date) -> dict[str, int]:
        rows = db.execute(select(SentimentVisit.source, func.sum(SentimentVisit.count)).where(
            SentimentVisit.day >= start, SentimentVisit.day < start + timedelta(days=7)).group_by(SentimentVisit.source))
        return {s: int(n) for s, n in rows}

    def people(*where) -> int:
        return db.scalar(select(func.count(SentimentSubscriber.id)).where(*where)) or 0

    now, before = visits(monday), visits(monday - timedelta(days=7))
    Sub = SentimentSubscriber
    joined = db.execute(select(Sub.source, func.count()).where(Sub.confirmed_at >= begin, Sub.confirmed_at < end).group_by(Sub.source)).all()
    mails = dict(db.execute(select(SentimentDelivery.status, func.count()).where(
        SentimentDelivery.created_at >= begin, SentimentDelivery.created_at < end).group_by(SentimentDelivery.status)).all())
    top = sorted(now.items(), key=lambda kv: -kv[1])[:10]
    return [
        f"访问 {sum(now.values())} 次，再前一周 {sum(before.values())} 次。",
        "来源：" + ("、".join(f"{s} {n}" for s, n in top) or "暂无") + "。",
        f"新确认订阅 {sum(n for _, n in joined)} 人" + ("（" + "、".join(f"{s or 'direct'} {n}" for s, n in joined) + "）" if joined else "")
        + f"，退订 {people(Sub.unsubscribed_at >= begin, Sub.unsubscribed_at < end)} 人。",
        f"现在共有 {people(Sub.status == 'active')} 人订阅，其中 {people(Sub.status == 'active', Sub.weekly.is_(True))} 人收每周小结；"
        f"还有 {people(Sub.status == 'pending')} 人填了邮箱没确认。",
        f"发出提醒和小结 {mails.get('sent', 0)} 封，没发成 {mails.get('failed', 0)} 封。",
    ]


def send_report(db: Session, settings: Settings, today: date) -> bool:
    """每周一发上一周的统计；周一没发成就顺延到下一次运行。"""
    if not (settings.sentiment_owner_email and mailer.is_configured(settings)):
        return False
    monday = today - timedelta(days=today.weekday() + 7)
    done = db.get(SentimentSnapshot, KEY)
    if done and done.payload_json["week"] >= monday.isoformat():
        return False
    draft = (done.payload_json if done else {}).get("draft", {})
    if draft.get("week") != monday.isoformat():  # 先存稿再发：重试时内容不变，Resend 才认得出是同一封
        draft = {"week": monday.isoformat(), "lines": summary(db, monday)}
        db.merge(SentimentSnapshot(key=KEY, payload_json={"week": done.payload_json["week"] if done else "", "draft": draft}))
        db.commit()
    mailer.send(settings, mailer.report(settings, monday, draft["lines"]), key=f"sentiment-report-{monday}")
    db.merge(SentimentSnapshot(key=KEY, payload_json={"week": monday.isoformat()}))
    db.commit()
    return True
