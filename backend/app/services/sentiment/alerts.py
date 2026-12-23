"""近期触发的邮件成稿。群发由外部定时任务通过 Resend 完成，名单与退订都由 Resend 管理。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import SentimentEvent
from app.services.sentiment.season import term_on

MAX_AGE = timedelta(days=5)  # 覆盖周末；同一条是否发过由定时任务按 name 判断
UNSUBSCRIBE = "{{{RESEND_UNSUBSCRIBE_URL}}}"  # Resend 群发时替换成每个人自己的退订链接
FONT = "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',Arial,sans-serif"


def _html(subject: str, body: str, url: str, day: date) -> str:
    term, color = term_on(day)
    title, *rest = [line for line in body.split("\n") if line and not line.startswith("查看数据：")]
    paragraphs = "".join(f'<p style="margin:0 0 14px;font-size:16px;line-height:1.7;color:#10212e;">{escape(line)}</p>' for line in rest)
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">'
        f'<title>{escape(subject)}</title></head><body style="margin:0;padding:0;background:#ffffff;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td align="center">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;{FONT};">'
        f'<tr><td bgcolor="{color}" style="background:{color};padding:28px 24px;">'
        f'<div style="font-size:14px;color:#ffffff;">A 股情绪　{term}</div>'
        f'<div style="font-size:26px;line-height:1.35;font-weight:700;color:#ffffff;">{escape(title)}</div></td></tr>'
        f'<tr><td style="padding:26px 24px 8px;">{paragraphs}'
        f'<p style="margin:8px 0 22px;"><a href="{escape(url)}" style="display:inline-block;padding:13px 24px;border-radius:4px;'
        f'background:{color};color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">看看过去几次后来怎样</a></p></td></tr>'
        '<tr><td style="padding:16px 24px 32px;border-top:1px solid #d5dee5;font-size:13px;line-height:1.7;color:#4d6170;">'
        '历史不代表将来，本邮件不构成投资建议。你收到这封信，是因为订阅了每日简报；退订后，简报和信号邮件都不会再发。'
        f'<a href="{UNSUBSCRIBE}" style="color:#4d6170;">退订</a></td></tr></table></td></tr></table></body></html>'
    )


def recent(db: Session, public_url: str, now: datetime | None = None) -> list[dict]:
    since = (now or datetime.utcnow()) - MAX_AGE
    events = db.scalars(select(SentimentEvent).where(SentimentEvent.created_at >= since).order_by(SentimentEvent.id)).all()
    return [{"name": f"A股情绪信号 {e.id} {e.signal_id} {e.day.isoformat()}", "subject": e.subject,
             "html": _html(e.subject, e.body, f"{public_url}/sentiment", e.day),
             "text": f"{e.body}\n\n退订（简报和信号邮件都会停发）：{UNSUBSCRIBE}"} for e in events]
