"""SMTP 发信。未配置 SMTP_* 时视为不可用。"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings


def is_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def unsubscribe_page(settings: Settings, token: str) -> str:
    return f"{settings.sentiment_public_url}/sentiment/unsubscribe?token={token}"


def build_message(settings: Settings, to: str, subject: str, body: str, token: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    if token:
        body = f"{body}\n\n退订：{unsubscribe_page(settings, token)}"
        # RFC 8058：邮箱客户端自带的“退订”按钮会直接 POST 到这个地址。
        msg["List-Unsubscribe"] = f"<{settings.sentiment_public_url}/api/v1/sentiment/unsubscribe?token={token}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(body)
    return msg


def send(settings: Settings, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        client = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20, context=context)
    else:
        client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
    with client:
        if settings.smtp_port != 465:
            client.starttls(context=context)
        if settings.smtp_user:
            client.login(settings.smtp_user, settings.smtp_password)
        client.send_message(message)
