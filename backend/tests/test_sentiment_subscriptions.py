import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.routes.sentiment as routes
from app.db.session import get_db
from app.models.entities import (SentimentDelivery, SentimentEvent, SentimentPoint, SentimentSnapshot,
                                 SentimentSubscriber)
from app.services.sentiment import mailer, scheduler, update, subscriptions as subs

SETTINGS = SimpleNamespace(smtp_host="smtp.test", smtp_port=587, smtp_user="", smtp_password="",
                           smtp_from="a@example.com", sentiment_public_url="https://s.example.com")


@pytest.fixture()
def Session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (SentimentPoint, SentimentSnapshot, SentimentEvent, SentimentSubscriber, SentimentDelivery):
        model.__table__.create(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send", lambda settings, msg: sent.append(msg))
    return sent


@pytest.fixture()
def client(Session, outbox, monkeypatch):
    monkeypatch.setattr(routes, "get_settings", lambda: SETTINGS)
    routes._recent.clear()
    app = FastAPI()
    app.include_router(routes.router)

    def db():
        with Session() as s:
            yield s
    app.dependency_overrides[get_db] = db
    return TestClient(app)


def _active(db, email="u@example.com", when=None):
    s = SentimentSubscriber(email=email, token=email, status="active", confirmed_at=when or datetime(2026, 1, 1))
    db.add(s); db.commit()
    return s


def _event(db, when, signal="x"):
    e = SentimentEvent(signal_id=signal, day=when.date(), subject="主题", body="正文", created_at=when)
    db.add(e); db.commit()
    return e


def test_double_opt_in_then_unsubscribe(client, Session, outbox):
    assert client.post("/sentiment/subscribe", json={"email": " U@Example.com "}).status_code == 202
    with Session() as db:
        sub = db.scalar(select(SentimentSubscriber))
        assert (sub.email, sub.status) == ("u@example.com", "pending")
    assert sub.token in outbox[0].get_content()
    assert client.post("/sentiment/confirm", json={"token": sub.token}).status_code == 200
    # 已激活者再次提交：响应相同且不再发信
    assert client.post("/sentiment/subscribe", json={"email": "u@example.com"}).status_code == 202
    assert len(outbox) == 1
    # RFC 8058 一键退订带表单正文
    r = client.post(f"/sentiment/unsubscribe?token={sub.token}", data={"List-Unsubscribe": "One-Click"})
    assert r.status_code == 200
    assert client.post("/sentiment/confirm", json={"token": sub.token}).status_code == 404


@pytest.mark.parametrize("email", ["bad", "a@b", "a b@example.com", "a@example.com\r\nBcc: x@y.com"])
def test_rejects_bad_email(client, outbox, email):
    assert client.post("/sentiment/subscribe", json={"email": email}).status_code == 422
    assert outbox == []


def test_confirmation_cooldown_and_hourly_cap(Session, outbox):
    now = datetime(2026, 1, 1, 12)
    with Session() as db:
        subs.request_subscription(db, SETTINGS, "a@example.com", now)
        subs.request_subscription(db, SETTINGS, "a@example.com", now + timedelta(hours=23))
        assert len(outbox) == 1
        for i in range(subs.CONFIRM_HOURLY_CAP - 1):
            subs.request_subscription(db, SETTINGS, f"u{i}@example.com", now)
        with pytest.raises(subs.RateLimited):
            subs.request_subscription(db, SETTINGS, "z@example.com", now)


def test_can_resubscribe_right_after_unsubscribing(Session, outbox):
    now = datetime(2026, 1, 1)
    with Session() as db:
        subs.request_subscription(db, SETTINGS, "a@example.com", now)
        first = db.scalar(select(SentimentSubscriber)).token
        assert subs.confirm(db, first) and subs.unsubscribe(db, first)
        for minutes in (5, 10):  # 第二次重复提交仍受冷却限制
            subs.request_subscription(db, SETTINGS, "a@example.com", now + timedelta(minutes=minutes))
        assert len(outbox) == 2 and db.scalar(select(SentimentSubscriber)).token != first


def test_failed_confirmation_can_be_retried(Session, monkeypatch):
    def boom(*_): raise OSError
    monkeypatch.setattr(mailer, "send", boom)
    with Session() as db:
        with pytest.raises(OSError):
            subs.request_subscription(db, SETTINGS, "a@example.com", datetime(2026, 1, 1))
        token = db.scalar(select(SentimentSubscriber)).token
        monkeypatch.setattr(mailer, "send", lambda *_: None)
        subs.request_subscription(db, SETTINGS, "a@example.com", datetime(2026, 1, 1, 0, 11))
        row = db.scalar(select(SentimentSubscriber))
        assert row.confirm_sent_at == datetime(2026, 1, 1, 0, 11) and row.token == token


def test_one_ip_cannot_use_up_the_quota(client):
    codes = [client.post("/sentiment/subscribe", json={"email": f"u{i}@example.com"}, headers={"X-Real-IP": "1.1.1.1"}).status_code for i in range(6)]
    assert codes == [202] * 5 + [429]
    assert client.post("/sentiment/subscribe", json={"email": "z@example.com"}, headers={"X-Real-IP": "2.2.2.2"}).status_code == 202


def test_alert_sent_once_with_unsubscribe_header(Session, outbox):
    now = datetime(2026, 5, 1)
    with Session() as db:
        _active(db); _event(db, now)
        assert subs.deliver_pending(db, SETTINGS, now)["sent"] == 1
        assert subs.deliver_pending(db, SETTINGS, now)["sent"] == 0
    assert "One-Click" in outbox[0]["List-Unsubscribe-Post"]
    assert "退订" in outbox[0].get_content()


def test_no_alert_for_pending_late_joiner_or_stale_event(Session, outbox):
    now = datetime(2026, 5, 10)
    with Session() as db:
        db.add(SentimentSubscriber(email="p@example.com", token="p", status="pending")); db.commit()
        _active(db, "late@example.com", now + timedelta(hours=1))
        _active(db, "old@example.com")
        _event(db, now - timedelta(days=4))
        subs.deliver_pending(db, SETTINGS, now)
        assert outbox == []


def test_delivery_retries_are_bounded(Session, monkeypatch):
    calls = []
    def boom(*_): calls.append(1); raise OSError
    monkeypatch.setattr(mailer, "send", boom)
    now = datetime(2026, 5, 1)
    with Session() as db:
        _active(db); _event(db, now)
        for _ in range(5):
            subs.deliver_pending(db, SETTINGS, now)
    assert len(calls) == subs.MAX_ATTEMPTS


def test_unconfigured_mail_disables_subscription(client, monkeypatch, Session):
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(**{**vars(SETTINGS), "smtp_host": ""}))
    assert client.post("/sentiment/subscribe", json={"email": "u@example.com"}).status_code == 503


def test_snapshot_missing_then_served(client, Session):
    detail = client.get("/sentiment/snapshot")
    assert detail.status_code == 503 and detail.json()["detail"]["done"] == 0
    with Session() as db:
        db.add(SentimentPoint(series="sh", day=date(2026, 1, 5), value=1.0))
        db.add(SentimentSnapshot(key="status", payload_json={"failed": {"margin": "ConnectTimeout"}})); db.commit()
    loading = client.get("/sentiment/snapshot").json()["detail"]
    assert (loading["code"], loading["done"], loading["failed"]) == ("loading", 1, {"margin": "ConnectTimeout"})
    with Session() as db:
        db.add(SentimentSnapshot(key="latest", payload_json={"as_of": "2026-01-01"})); db.commit()
    body = client.get("/sentiment/snapshot").json()
    assert body["as_of"] == "2026-01-01" and body["subscribe_enabled"] is True


def _loop_waits(monkeypatch, code, n):
    waits, crashes = [], []

    async def sleep(seconds):
        waits.append(seconds)
        if len(waits) == n + 1:
            raise asyncio.CancelledError

    async def run():
        if isinstance(code, Exception):
            raise code
        return code

    monkeypatch.setattr(scheduler, "run_update", run)
    monkeypatch.setattr(scheduler, "_record_crash", crashes.append)
    monkeypatch.setattr(scheduler, "next_run", lambda now: now + timedelta(hours=9))
    monkeypatch.setattr(scheduler.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(scheduler._loop())
    return waits[1:], crashes


@pytest.mark.parametrize("code, reason", [(update.PARTIAL, None), (-9, "exit -9"), (TimeoutError(), "TimeoutError")])
def test_failed_run_is_retried_soon_but_not_forever(monkeypatch, code, reason):
    waits, crashes = _loop_waits(monkeypatch, code, scheduler.MAX_RETRIES + 2)
    assert waits[:-2] == [scheduler.RETRY_DELAY] * scheduler.MAX_RETRIES
    assert waits[-2] > 8 * 3600 and waits[-1] == scheduler.RETRY_DELAY
    assert set(crashes) == ({reason} if reason else set())


def test_successful_run_waits_for_next_slot(monkeypatch):
    waits, crashes = _loop_waits(monkeypatch, 0, 1)
    assert waits[0] > 8 * 3600 and not crashes
    assert scheduler.PARTIAL == update.PARTIAL


def test_alerts_are_ready_to_send_and_expire(client, Session):
    assert client.get("/sentiment/alerts").json() == {"as_of": None, "failed_sources": [], "alerts": []}
    now = datetime.utcnow()
    with Session() as db:
        for age, signal in ((1, "fresh"), (6, "old")):
            db.add(SentimentEvent(signal_id=signal, day=date(2026, 5, 1), subject="[A股情绪] <名称>", created_at=now - timedelta(days=age),
                                  body="名称（2026-05-01）\n强度 <70> 分\n\n查看数据：https://s.example.com/sentiment"))
        db.commit()
    (alert,) = client.get("/sentiment/alerts").json()["alerts"]
    assert alert["name"].startswith("A股情绪信号 ") and alert["name"].endswith(" fresh 2026-05-01")
    assert "强度 &lt;70&gt; 分" in alert["html"] and "<70>" not in alert["html"]
    for part in (alert["html"], alert["text"]):
        assert part.count("{{{RESEND_UNSUBSCRIBE_URL}}}") == 1 == part.count("{{")


def test_crash_reason_is_shown_while_loading(client, Session):
    with Session() as db:
        update.record_crash(db, "exit -9")
    assert client.get("/sentiment/snapshot").json()["detail"]["failed"] == {"run": "exit -9"}


def test_scheduler_is_off_by_default_and_uses_beijing_time():
    assert scheduler.start_scheduler(SimpleNamespace(sentiment_enabled=False)) is None
    n = scheduler.next_run(datetime(2026, 1, 1, 13, 45, tzinfo=timezone.utc))  # 21:45 CST
    assert (n.day, n.hour, n.minute) == (2, 9, 10)
