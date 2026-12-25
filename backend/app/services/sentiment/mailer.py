"""经 Resend 的 HTTPS 接口发信（主机商默认封锁 SMTP 端口）。未配置密钥时视为不可用。"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from html import escape

import httpx

from app.core.config import Settings
from app.services.sentiment.season import term_on

API = "https://api.resend.com/emails"
FONT = "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',Arial,sans-serif"


class QuotaExceeded(Exception):
    """当天或当月的发信额度用完，继续发也不会成功。"""


def is_configured(settings: Settings) -> bool:
    return bool(settings.sentiment_resend_key and settings.sentiment_mail_from)


def _html(title: str, lines: list[str], button: str, url: str, footer: str, day: date) -> str:
    term, color = term_on(day)
    paragraphs = "".join(f'<p style="margin:0 0 14px;font-size:16px;line-height:1.7;color:#10212e;">{escape(line)}</p>' for line in lines)
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">'
        f'<title>{escape(title)}</title></head><body style="margin:0;padding:0;background:#ffffff;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td align="center">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;{FONT};">'
        f'<tr><td bgcolor="{color}" style="background:{color};padding:28px 24px;">'
        f'<div style="font-size:14px;color:#ffffff;">A 股情绪　{term}</div>'
        f'<div style="font-size:26px;line-height:1.35;font-weight:700;color:#ffffff;">{escape(title)}</div></td></tr>'
        f'<tr><td style="padding:26px 24px 8px;">{paragraphs}'
        f'<p style="margin:8px 0 22px;"><a href="{escape(url)}" style="display:inline-block;padding:13px 24px;border-radius:4px;'
        f'background:{color};color:#ffffff;font-size:16px;font-weight:700;text-decoration:none;">{escape(button)}</a></p></td></tr>'
        f'<tr><td style="padding:16px 24px 32px;border-top:1px solid #d5dee5;font-size:13px;line-height:1.7;color:#4d6170;">{footer}'
        '</td></tr></table></td></tr></table></body></html>'
    )


def confirmation(settings: Settings, to: str, token: str, weekly: bool = True, resume: bool = False) -> dict:
    """resume：已经订阅、停过小结的人想重新收小结。"""
    title = "重新收每周小结" if resume else "确认订阅"
    link = f"{settings.sentiment_public_url}/sentiment/confirm?token={token}{'&weekly=1' if resume else ''}"
    lines = ["你在 A 股情绪网站填了这个邮箱。点下面的按钮确认后，要紧的信号出现时，我们会发邮件告诉你。" + ("每个周末还有一封小结。" if weekly else "")]
    if resume:
        lines = ["你在 A 股情绪网站选了每周小结。点下面的按钮确认后，每个周末会收到一封。"]
    footer = "如果不是你本人填的，忽略这封邮件就行，不确认就什么都不会变。"
    return {"from": settings.sentiment_mail_from, "to": [to], "subject": f"{title}：A 股情绪" if resume else "确认订阅 A 股情绪",
            "html": _html(title, lines, title, link, footer, (datetime.utcnow() + timedelta(hours=8)).date()),
            "text": f"{lines[0]}\n{link}\n\n{footer}"}


def alert(settings: Settings, to: str, subject: str, body: str, day: date, token: str, weekly: bool = False) -> dict:
    title, *lines = [line for line in body.split("\n") if line and not line.startswith("查看数据：")]
    page = f"{settings.sentiment_public_url}/sentiment/unsubscribe?token={token}{'&weekly=1' if weekly else ''}"
    note = "历史不代表将来，本邮件不构成投资建议。你收到这封信，是因为订阅了 A 股情绪。"
    return {"from": settings.sentiment_mail_from, "to": [to], "subject": subject,
            "html": _html(title, lines, "打开网站看看" if weekly else "看看过去几次后来怎样", f"{settings.sentiment_public_url}/sentiment",
                          f'{note}<a href="{escape(page)}" style="color:#4d6170;">退订</a>', day),
            "text": f"{body}\n\n{note}\n退订：{page}",
            # RFC 8058：邮箱客户端自带的“退订”按钮会直接 POST 到这个地址
            "headers": {"List-Unsubscribe": f"<{settings.sentiment_public_url}/api/v1/sentiment/unsubscribe?token={token}>",
                        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}}


def report(settings: Settings, monday: date, lines: list[str]) -> dict:
    title = f"上周的访问和订阅（{monday.month} 月 {monday.day} 日起）"
    return {"from": settings.sentiment_mail_from, "to": [settings.sentiment_owner_email], "subject": f"[A股情绪 站长] {lines[0]}",
            "html": _html(title, lines, "打开网站", f"{settings.sentiment_public_url}/sentiment", "只发给站长。", monday),
            "text": "\n".join([title, *lines])}


def send(settings: Settings, message: dict, key: str | None = None) -> None:
    """key 相同的请求 Resend 只会发一次，重试时不会重复投递。"""
    headers = {"Authorization": f"Bearer {settings.sentiment_resend_key}", "User-Agent": "sentiment-mailer/1.0"}
    if key:
        headers["Idempotency-Key"] = key
    for wait in (1, 2, None):
        response = httpx.post(API, json=message, headers=headers, timeout=20)
        if response.status_code != 429:
            break
        try:
            name = str(response.json().get("name", ""))
        except ValueError:
            name = ""
        if "quota" in name:
            raise QuotaExceeded(name)
        if wait:
            time.sleep(wait)
    response.raise_for_status()
