import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.routes.sentiment as routes
from app.db.session import get_db
from app.models.entities import (SentimentDelivery, SentimentEvent, SentimentPoint, SentimentSnapshot,
                                 SentimentSubscriber, SentimentVisit)
from app.services.sentiment import mailer, scheduler, stats, update, subscriptions as subs

SETTINGS = SimpleNamespace(sentiment_resend_key="k", sentiment_mail_from="A <a@example.com>", sentiment_public_url="https://s.example.com")


@pytest.fixture()
def Session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (SentimentPoint, SentimentSnapshot, SentimentEvent, SentimentSubscriber, SentimentDelivery, SentimentVisit):
        model.__table__.create(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send", lambda settings, msg, key=None: sent.append(msg))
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
    assert sub.token in outbox[0]["text"] and sub.token in outbox[0]["html"]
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
    def boom(*_, **__): raise OSError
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
    assert "One-Click" in outbox[0]["headers"]["List-Unsubscribe-Post"]
    for part in (outbox[0]["html"], outbox[0]["text"]):
        assert "https://s.example.com/sentiment/unsubscribe?token=u@example.com" in part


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
    def boom(*_, **__): calls.append(1); raise OSError
    monkeypatch.setattr(mailer, "send", boom)
    now = datetime(2026, 5, 1)
    with Session() as db:
        _active(db); _event(db, now)
        for _ in range(5):
            subs.deliver_pending(db, SETTINGS, now)
    assert len(calls) == subs.MAX_ATTEMPTS


def test_unconfigured_mail_disables_subscription(client, monkeypatch, Session):
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(**{**vars(SETTINGS), "sentiment_resend_key": ""}))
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


def test_alert_text_is_escaped_in_html():
    mail = mailer.alert(SETTINGS, "u@example.com", "主题", "名称（2026-05-01）\n强度 <70> 分\n\n查看数据：https://s.example.com/sentiment", date(2026, 5, 1), "t")
    assert "强度 &lt;70&gt; 分" in mail["html"] and "<70>" not in mail["html"] and "谷雨" in mail["html"]


def test_quota_stops_sending_and_resumes_later(Session, monkeypatch):
    calls = []
    def full(*_, **__): calls.append(1); raise mailer.QuotaExceeded("daily_quota_exceeded")
    monkeypatch.setattr(mailer, "send", full)
    now = datetime(2026, 5, 1)
    with Session() as db:
        _active(db, "a@example.com"); _active(db, "b@example.com"); _event(db, now)
        for _ in range(5):
            subs.deliver_pending(db, SETTINGS, now)
        assert len(calls) == 5  # 每次运行碰到额度用完就停
        monkeypatch.setattr(mailer, "send", lambda *_, **__: None)
        assert subs.deliver_pending(db, SETTINGS, now) == {"sent": 2, "failed": 0}


def _resend(monkeypatch, *replies):
    requests, queue = [], list(replies)
    def post(url, **kw):
        requests.append((url, kw))
        status, body = queue.pop(0)
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))
    monkeypatch.setattr(mailer.httpx, "post", post)
    monkeypatch.setattr(mailer.time, "sleep", lambda _: None)
    return requests


def test_send_waits_out_rate_limit_and_reuses_the_key(monkeypatch):
    requests = _resend(monkeypatch, (429, {"name": "rate_limit_exceeded"}), (200, {"id": "x"}))
    mailer.send(SETTINGS, {"to": ["u@example.com"]}, key="e-1")
    assert [r[1]["headers"]["Idempotency-Key"] for r in requests] == ["e-1", "e-1"]
    assert requests[0][1]["headers"]["Authorization"] == "Bearer k"


@pytest.mark.parametrize("status, name, error", [(429, "daily_quota_exceeded", mailer.QuotaExceeded), (403, "invalid_api_key", httpx.HTTPStatusError)])
def test_send_reports_failures(monkeypatch, status, name, error):
    _resend(monkeypatch, (status, {"name": name}))
    with pytest.raises(error):
        mailer.send(SETTINGS, {})


def test_crash_reason_is_shown_while_loading(client, Session):
    with Session() as db:
        update.record_crash(db, "exit -9")
    assert client.get("/sentiment/snapshot").json()["detail"]["failed"] == {"run": "exit -9"}


def test_scheduler_is_off_by_default_and_uses_beijing_time():
    assert scheduler.start_scheduler(SimpleNamespace(sentiment_enabled=False)) is None
    n = scheduler.next_run(datetime(2026, 1, 1, 13, 45, tzinfo=timezone.utc))  # 21:45 CST
    assert (n.day, n.hour, n.minute) == (2, 9, 10)


def _member(db, email, weekly=True, **more):
    db.add(SentimentSubscriber(email=email, status="active", token=email, weekly=weekly, confirmed_at=datetime(2026, 1, 1), **more))
    db.commit()


def test_weekly_goes_only_to_those_who_want_it_and_after_alerts(Session, outbox):
    with Session() as db:
        _member(db, "all@example.com")
        _member(db, "alerts@example.com", weekly=False)
        db.add(SentimentEvent(signal_id="weekly", day=date.today(), subject="小结", body="一\n二"))
        db.add(SentimentEvent(signal_id="x", day=date.today(), subject="提醒", body="一\n二"))
        db.commit()
        assert subs.deliver_pending(db, SETTINGS)["sent"] == 3
    assert [(m["to"][0], m["subject"]) for m in outbox] == [
        ("all@example.com", "提醒"), ("alerts@example.com", "提醒"), ("all@example.com", "小结")]
    assert "&weekly=1" in outbox[2]["text"] and "&weekly=1" not in outbox[0]["text"]


def test_can_stop_only_the_weekly_mail(client, Session):
    with Session() as db:
        _member(db, "a@example.com")
    assert client.post("/sentiment/unsubscribe?token=a@example.com&weekly_only=true").status_code == 200
    with Session() as db:
        sub = db.scalar(select(SentimentSubscriber))
        assert (sub.status, sub.weekly) == ("active", False)


def test_choice_and_source_are_stored(client, Session):
    client.post("/sentiment/subscribe", json={"email": "a@example.com", "weekly": False, "source": "www.ZhiHu.com"})
    with Session() as db:
        sub = db.scalar(select(SentimentSubscriber))
        assert (sub.weekly, sub.source) == (False, "zhihu.com")


def test_visits_are_counted_by_source_without_personal_data(client, Session):
    for source in ("wechat", "wechat", "<b>", ""):
        assert client.post("/sentiment/visit", json={"source": source}).status_code == 204
    with Session() as db:
        assert {v.source: v.count for v in db.scalars(select(SentimentVisit))} == {"wechat": 2, "b": 1, "direct": 1}


def test_visit_sources_are_bounded(Session, monkeypatch):
    monkeypatch.setattr(stats, "MAX_SOURCES", 2)
    with Session() as db:
        for name in ("a", "b", "c", "d", ""):
            stats.count_visit(db, name)
        assert {v.source: v.count for v in db.scalars(select(SentimentVisit))} == {"a": 1, "b": 1, "other": 2, "direct": 1}


def test_owner_report_covers_last_week_once(Session, outbox):
    settings = SimpleNamespace(**vars(SETTINGS), sentiment_owner_email="owner@example.com")
    with Session() as db:
        stats.count_visit(db, "wechat", date(2026, 1, 11))  # 周日
        stats.count_visit(db, "wechat", date(2026, 1, 12))  # 周一，算下一周
        _member(db, "a@example.com", source="wechat")
        db.scalar(select(SentimentSubscriber)).confirmed_at = datetime(2026, 1, 4, 16)  # 北京时间周一零点
        db.commit()
        assert not stats.send_report(db, SimpleNamespace(**vars(SETTINGS), sentiment_owner_email=""), date(2026, 1, 12))
        assert stats.send_report(db, settings, date(2026, 1, 12))
        assert not stats.send_report(db, settings, date(2026, 1, 18))
        assert stats.send_report(db, settings, date(2026, 1, 19))
    assert outbox[0]["to"] == ["owner@example.com"]
    assert "访问 1 次" in outbox[0]["text"] and "新确认订阅 1 人（wechat 1）" in outbox[0]["text"]
    assert "a@example.com" not in outbox[0]["text"]


def test_last_choice_before_confirming_wins(client, Session, outbox):
    for weekly in (True, False):
        client.post("/sentiment/subscribe", json={"email": "a@example.com", "weekly": weekly})
    with Session() as db:
        assert db.scalar(select(SentimentSubscriber)).weekly is False
    assert len(outbox) == 1


def test_resuming_the_weekly_needs_confirmation_by_mail(client, Session, outbox):
    with Session() as db:
        _member(db, "a@example.com", weekly=False)
    for _ in range(2):
        client.post("/sentiment/subscribe", json={"email": "a@example.com", "weekly": True})
    with Session() as db:
        sub = db.scalar(select(SentimentSubscriber))
        assert (sub.status, sub.weekly) == ("active", False) and len(outbox) == 1 and "&weekly=1" in outbox[0]["text"]
        before = sub.confirmed_at
    client.post("/sentiment/confirm", json={"token": "a@example.com", "weekly": True})
    with Session() as db:
        sub = db.scalar(select(SentimentSubscriber))
        assert sub.weekly is True and sub.confirmed_at == before


def test_stopping_the_weekly_after_leaving_says_so(client, Session):
    with Session() as db:
        _member(db, "a@example.com")
    client.post("/sentiment/unsubscribe?token=a@example.com")
    assert client.post("/sentiment/unsubscribe?token=a@example.com&weekly_only=true").json()["status"] == "unsubscribed"


def test_chinese_channel_names_are_kept():
    assert stats.clean_source("小红书 <1>") == "小红书1"


def test_owner_report_retry_sends_the_same_text(Session, monkeypatch):
    settings, sent = SimpleNamespace(**vars(SETTINGS), sentiment_owner_email="o@example.com"), []

    def send(_, message, key):
        sent.append((key, message))
        if len(sent) == 1:
            raise httpx.ReadTimeout("")
    monkeypatch.setattr(mailer, "send", send)
    with Session() as db:
        with pytest.raises(httpx.ReadTimeout):
            stats.send_report(db, settings, date(2026, 1, 12))
        _member(db, "new@example.com")
        assert stats.send_report(db, settings, date(2026, 1, 12))
    assert sent[0] == sent[1]
