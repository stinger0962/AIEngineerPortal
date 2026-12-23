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
    strict = {"lowvol_neglect": (0,), "speculative_heat": (0, 1), "speculative_exhaustion": (0,), "defensive_abandoned": (0,)}
    for key, parts in near.gaps(panel).items():
        met = pd.concat([(g < 0) if i in strict.get(key, ()) else (g <= 0) for i, g in enumerate(parts)], axis=1).all(axis=1)
        known = pd.concat(parts, axis=1).notna().all(axis=1)
        assert known.sum() > 200 and (met == getattr(signals, key)(panel))[known].all(), key


def test_every_mailable_signal_has_a_distance():
    assert set(near.gaps(signals.build_panel(make_points(700)))) == {s["id"] for s in signals.SIGNALS} - {"fragility"}


def _week(panel):
    end = [d for d in panel.index if d.weekday() == 4][-1]
    P = panel[:end]
    payload = {**signals.snapshot(P), "failed_sources": []}
    return P, payload, (end - pd.Timedelta(days=4)).date()


def _live(signal, monday, **more):
    day = monday.isoformat()
    return {"signal": signal, "day": day, "end": day, "published": day, "outcome": None, "hit": None, **more}


def _signal(**more):
    return {"id": "speculative_heat", "name": "甲", "mails": True, "active": False, "plain": "", "outcome": "跌了",
            "record": {"n": 9, "hits": 6}, "firings": [], **more}


def test_misses_are_reported_even_when_they_cost_the_signal_its_score(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal(mails=False)]
    live = [_live("speculative_heat", monday, day="2020-01-01", published="2020-01-01", outcome=4.0, hit=False)]
    body = weekly.compose(P, payload, live, {}, monday, "https://s")[1]
    assert "大盘涨了 4.0%，和预想相反" in body
    payload["signals"] = [_signal(mails=False, firings=[{"day": "2020-01-03", "end": monday.isoformat(), "outcome": 4.0, "hit": False}])]
    assert weekly.compose(P, payload, live, {}, monday, "https://s")[1].count("满三个月") == 1  # 修订后挪了两天，仍是同一次


def test_weekly_never_denies_an_alert_that_was_sent(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal(active=None)]
    subject, body = weekly.compose(P, payload, [_live("speculative_heat", monday)], {}, monday, "https://s")
    assert "「甲」出现了" in subject and "没有新苗头" not in body
    subject, body = weekly.compose(P, payload, [], {}, monday, "https://s")
    assert "没有新苗头" not in subject and "暂时没法判断" in body


def test_weekly_reports_new_signals_and_results(panel):
    P, payload, monday = _week(panel)
    base = {"mails": True, "plain": "", "outcome": "跌了", "record": {"n": 9, "hits": 6}}
    payload["signals"] = [
        {**base, "id": "speculative_heat", "name": "甲", "active": True, "firings": [
            {"day": "2020-01-01", "end": monday.isoformat(), "outcome": -3.2, "hit": True}, {"day": monday.isoformat(), "end": None, "outcome": None, "hit": None}]},
        {**base, "id": "small_cap_surge", "name": "乙", "active": False, "firings": []}]
    subject, body = weekly.compose(P, payload, [_live("speculative_heat", monday)], {"small_cap_surge": 91}, monday, "https://s")
    assert "「甲」出现了" in subject and "三个月后有 6 次大盘跌了" in body
    assert "大盘跌了 3.2%，和预想一样" in body and "「乙」：2019 年以来，91%" in body and "还亮着" not in body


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
    db.add_all([SentimentEvent(signal_id="speculative_heat", day=old, subject="", body=""),
                SentimentEvent(signal_id="small_cap_surge", day=last, subject="", body=""),
                SentimentEvent(signal_id="small_cap_surge", day=date(2001, 1, 1), subject="", body=""),  # 数据里已没有这一天，也要留着
                SentimentEvent(signal_id="weekly", day=last, subject="", body="")])
    db.commit()
    rows = update.live_record(db, panel)
    p = panel["all"].to_numpy()
    i = len(p) - 200
    assert [r["day"] for r in rows] == ["2001-01-01", old.isoformat(), last.isoformat()]
    assert rows[1]["outcome"] == round(100 * (p[i + 61] / p[i + 1] - 1), 1) and rows[1]["hit"] == (rows[1]["outcome"] < 0)
    assert rows[0]["outcome"] is rows[2]["outcome"] is None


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
