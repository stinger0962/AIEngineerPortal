from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.db import bootstrap
from app.models.entities import SentimentEvent, SentimentSnapshot
from app.services.sentiment import near, signals, update, weekly
from tests.test_sentiment_signals import make_points

SETTINGS = SimpleNamespace(sentiment_public_url="https://s")


@pytest.fixture(scope="module")
def panel():
    return signals.build_panel(make_points())


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    for model in (SentimentEvent, SentimentSnapshot):
        model.__table__.create(engine)
    with Session(engine) as session:
        yield session


def test_gaps_agree_with_the_rules(panel):
    for key, parts in near.gaps(panel).items():
        # 两处条件写的是不严格的大于等于
        met = pd.concat([(g <= 0) if (key, i) in {("lowvol_neglect", 1), ("top_combo", 0)} else (g < 0) for i, g in enumerate(parts)], axis=1).all(axis=1)
        known = pd.concat(parts, axis=1).notna().all(axis=1)
        assert known.sum() > 200 and (met == getattr(signals, key)(panel))[known].all(), key


def test_every_mailable_signal_has_a_distance():
    assert set(near.gaps(signals.build_panel(make_points(700)))) == {s["id"] for s in signals.SIGNALS if s["mails"]}


def _week(panel):
    end = [d for d in panel.index if d.weekday() == 4][-1]
    P = panel[:end]
    payload = {**signals.snapshot(P), "failed_sources": []}
    return P, payload, (end - pd.Timedelta(days=4)).date()


def _live(signal, monday, **more):
    day = monday.isoformat()
    return {"signal": signal, "day": day, "end": day, "published": day, "swing": None, "early": None, "hit": None, **more}


def _signal(**more):
    return {"id": "lowvol_neglect", "name": "甲", "leans": "down", "mails": True, "active": False, "plain": "",
            "record": {"n": 9, "hits": 6, "base_pct": 44}, "firings": [], "lit": [], **more}


def test_misses_are_reported_once(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal()]
    live = [_live("lowvol_neglect", monday, day="2020-01-01", published="2020-01-01", swing=4.0, early=9.1, hit=False)]
    body = weekly.compose(P, payload, live, {}, monday, "https://s")[1]
    assert "大盘先涨了 9.1%，后来从高点回撤了 4.0%，没到 10%，不算应验" in body
    payload["signals"] = [_signal(firings=[{"day": "2020-01-03", "end": monday.isoformat(), "swing": 4.0, "early": 9.1, "hit": False}])]
    assert weekly.compose(P, payload, live, {}, monday, "https://s")[1].count("满三个月") == 1  # 修订后挪了两天，仍是同一次


def test_weekly_never_denies_an_alert_that_was_sent(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal(active=None)]
    subject, body = weekly.compose(P, payload, [_live("lowvol_neglect", monday)], {}, monday, "https://s")
    assert "「甲」出现了" in subject and "没有新苗头" not in body
    subject, body = weekly.compose(P, payload, [], {}, monday, "https://s")
    assert "没有新苗头" not in subject and "暂时没法判断" in body


def test_weekly_reports_new_signals_and_results(panel):
    P, payload, monday = _week(panel)
    today = {"day": monday.isoformat(), "end": None, "swing": None, "early": None, "hit": None}
    payload["signals"] = [
        _signal(active=True, firings=[{"day": "2020-01-01", "end": monday.isoformat(), "swing": 15.2, "early": 6.1, "hit": True}, today]),
        _signal(id="panic_shock", name="乙", leans="up"),
        _signal(id="froth_crack", name="丙", mails=False, active=True, firings=[today])]
    subject, body = weekly.compose(P, payload, [_live("lowvol_neglect", monday)], {"panic_shock": 91}, monday, "https://s")
    assert "「甲」出现了" in subject and "过去 9 次，应验 6 次" in body
    assert "大盘先涨了 6.1%，后来从高点回撤了 15.2%，应验了" in body and "「乙」：2019 年以来，91%" in body and "现在亮着" not in body
    assert "这周新亮了「丙」" in body and "丙" not in subject
    # 条件已经不满足，但灯还亮着，不能说“还没出现”；只有小苗头时也不能说没有
    payload["signals"][1]["lit"] = [["2020-01-01", P.index[-1].date().isoformat()]]
    subject, body = weekly.compose(P, payload, [], {"panic_shock": 91}, monday, "https://s")
    assert "「乙」现在亮着" in body and "还没出现" not in body and "没有新苗头" not in subject + body and "有小苗头" in subject


def test_no_weekly_for_a_holiday_week(panel):
    P, payload, monday = _week(panel)
    assert weekly.compose(P, payload, [], {}, monday + pd.Timedelta(days=7), "https://s") is None


def test_weekly_recorded_once_per_week_on_the_weekend(db, panel):
    P, payload, monday = _week(panel)
    day = lambda n: monday + pd.Timedelta(days=n)  # noqa: E731
    go = lambda n, p=payload: weekly.record(db, P, p, [], {}, day(n), SETTINGS)  # noqa: E731
    assert go(4) == 0
    assert go(5, {**payload, "failed_sources": ["x"]}) == 0  # 周六数据没取全，再等等
    assert go(6, {**payload, "failed_sources": ["x"]}) == 1
    assert go(6) == 0 and len(db.scalars(select(SentimentEvent)).all()) == 1


def test_live_record_keeps_every_alert_and_fills_in_results(db, panel):
    old, last = panel.index[-200].date(), panel.index[-1].date()
    db.add_all([SentimentEvent(signal_id="lowvol_neglect", day=old, subject="", body=""),
                SentimentEvent(signal_id="panic_shock", day=last, subject="", body=""),
                SentimentEvent(signal_id="panic_shock", day=date(2001, 1, 1), subject="", body=""),  # 数据里已没有这一天，也要留着
                SentimentEvent(signal_id="weekly", day=last, subject="", body="")])
    db.commit()
    rows = update.live_record(db, panel)
    want = signals.settle(signals.paths(panel["all"], "down").iloc[-200])
    assert [r["day"] for r in rows] == ["2001-01-01", old.isoformat(), last.isoformat()]
    assert want["hit"] is not None and {k: rows[1][k] for k in want} == want
    assert rows[0]["swing"] is rows[2]["swing"] is None


def test_existing_subscriber_table_gains_the_new_columns(monkeypatch):
    monkeypatch.setattr(bootstrap, "INDEX_PATCHES", [])  # 其他功能的表，这里没有建
    engine = create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE sentiment_subscribers (id INTEGER PRIMARY KEY, email VARCHAR(254))"))
        c.execute(text("INSERT INTO sentiment_subscribers (email) VALUES ('a')"))
    bootstrap.apply_runtime_schema_patches(engine)
    bootstrap.apply_runtime_schema_patches(engine)
    assert {"weekly", "source", "unsubscribed_at"} <= {c["name"] for c in inspect(engine).get_columns("sentiment_subscribers")}
    with engine.connect() as c:
        assert c.execute(text("SELECT weekly, source FROM sentiment_subscribers")).one() == (1, "")
