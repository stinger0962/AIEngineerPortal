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
        # 这几处条件写的是不严格的大于等于
        met = pd.concat([(g <= 0) if (key, i) in {("lowvol_neglect", 1), ("top_combo", 0), ("falling_together", 1)} else (g < 0) for i, g in enumerate(parts)], axis=1).all(axis=1)
        known = pd.concat(parts, axis=1).notna().all(axis=1)
        assert known.sum() > 200 and (met == getattr(signals, key)(panel))[known].all(), key


def test_every_mailable_signal_has_a_distance():
    assert set(near.gaps(signals.build_panel(make_points(700)))) == {s["id"] for s in signals.SIGNALS if s["mails"]} - {"half_crash"}  # 只看一天的跌幅，没有远近可言


def _week(panel):
    end = [d for d in panel.index if d.weekday() == 4][-1]
    P = panel[:end]
    payload = {**signals.snapshot(P), "failed_sources": []}
    return P, payload, (end - pd.Timedelta(days=4)).date()


def _live(signal, monday, **more):
    day = monday.isoformat()
    return {"signal": signal, "day": day, "end": day, "published": day, "swing": None, "early": None, "hit": None, **more}


def _signal(**more):
    return {"id": "lowvol_neglect", "name": "甲", "leans": "down", "kind": "main", "mails": True, "active": False, "plain": "",
            "record": {"n": 9, "hits": 6, "base_pct": 44}, "firings": [], "lit": [], **more}


def test_trial_signals_are_left_out_of_the_weekly(panel):
    P, payload, monday = _week(panel)
    day = P.index[-1].date().isoformat()
    trial = _signal(id="volume_stall", name="试用的", kind="trial", mails=False, active=True, lit=[[day, day]],
                    firings=[{"day": day, "end": day, "swing": None, "early": None, "hit": None}])
    signals_ = [*(s for s in payload["signals"] if s["kind"] != "trial"), trial]
    assert weekly.compose(P, {**payload, "signals": signals_}, [], {}, monday, "https://s") == \
        weekly.compose(P, {**payload, "signals": signals_[:-1]}, [], {}, monday, "https://s")


def test_misses_are_reported_once(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal()]
    live = [_live("lowvol_neglect", monday, day="2020-01-01", published="2020-01-01", swing=4.0, early=9.1, hit=False)]
    body = weekly.compose(P, payload, live, {}, monday, "https://s")[1]
    assert "大盘先涨 9.1%，再从高点回撤 4.0%，不到 10%，落空" in body
    payload["signals"] = [_signal(firings=[{"day": "2020-01-03", "end": monday.isoformat(), "swing": 4.0, "early": 9.1, "hit": False}])]
    assert weekly.compose(P, payload, live, {}, monday, "https://s")[1].count("满三个月") == 1  # 修订后挪了两天，仍是同一次


def test_weekly_never_denies_an_alert_that_was_sent(panel):
    P, payload, monday = _week(panel)
    payload["signals"] = [_signal(active=None)]
    subject, body = weekly.compose(P, payload, [_live("lowvol_neglect", monday)], {}, monday, "https://s")
    assert "「甲」信号出现" in subject and "没有新信号" not in body
    subject, body = weekly.compose(P, payload, [], {}, monday, "https://s")
    assert "没有新信号" not in subject and "本周没有新信号" not in body and "暂时不能确定" in body


def test_weekly_reports_new_signals_and_results(panel):
    P, payload, monday = _week(panel)
    today = {"day": monday.isoformat(), "end": None, "swing": None, "early": None, "hit": None}
    payload["signals"] = [
        _signal(active=True, firings=[{"day": "2020-01-01", "end": monday.isoformat(), "swing": 15.2, "early": 6.1, "hit": True}, today]),
        _signal(id="falling_together", name="乙", leans="up"),
        _signal(id="froth_crack", name="丙", mails=False, active=True, firings=[today])]
    subject, body = weekly.compose(P, payload, [_live("lowvol_neglect", monday)], {"falling_together": 91}, monday, "https://s")
    assert "「甲」信号出现" in subject and "2019 年以来 9 次命中 6 次" in body
    assert "大盘先涨 6.1%，再从高点回撤 15.2%，命中" in body and "「乙」离触发条件已经不远，2019 年以来只有 9%" in body and "最近一个月还出现过" not in body
    assert "另外，「丙」本周刚出现" in body and "丙" not in subject
    # 条件已经不满足，但灯还亮着，不能再说离触发不远；只有不发邮件的信号时也不能说没有
    payload["signals"][1]["lit"] = [["2020-01-01", P.index[-1].date().isoformat()]]
    subject, body = weekly.compose(P, payload, [], {"falling_together": 91}, monday, "https://s")
    assert "最近一个月还出现过「乙」。" in body and "提醒过" not in body and "离触发条件" not in body  # 没发过邮件，不能说提醒过
    body = weekly.compose(P, payload, [_live("falling_together", monday - pd.Timedelta(days=14))], {"falling_together": 91}, monday, "https://s")[1]
    assert "「乙」最近一个月还出现过，近三个月已经提醒过" in body and "离触发条件" not in body and "没有新信号" not in subject + body and "1 个信号刚出现" in subject


def test_weekly_tells_whether_a_one_day_signal_was_mailed(panel):
    P, payload, monday = _week(panel)
    today, back = P.index[-1].date().isoformat(), lambda n: P.index[-n].date().isoformat()
    base = {"end": today, "swing": None, "early": None, "hit": None}
    payload["signals"] = [_signal(id="half_crash", name="戊", leans="up", firings=[{"day": back(30), **base}],
                                  lit=[[back(30), today]], again={"days": 7, "misses": 3, "last": today})]
    write = lambda live: weekly.compose(P, payload, live, {}, monday, "https://s")  # noqa: E731
    subject, body = write([])
    assert "「戊」本周出现过，没有单独发邮件。" in body and "提醒过" not in body and "没有新信号" not in subject + body
    assert "「戊」本周又出现了，近三个月已经提醒过，没有再发邮件。" in write([_live("half_crash", monday, day=back(20), published=back(20))])[1]
    subject, body = write([_live("half_crash", monday, day=today, published=today)])
    assert "「戊」信号出现" in subject and f"「戊」信号 {P.index[-1].month} 月 {P.index[-1].day} 日出现，离" in body and "像这样没有另计的有 7 天，命中 4 天，落空 3 天，平时的概率是 44%。" in body
    # 计过数的那次和后来提醒过的那天，满三个月时各报各的
    payload["signals"][0]["firings"][0].update(end=monday.isoformat(), swing=12.0, early=1.0, hit=True)
    assert "满三个月了：大盘先跌 1.0%" in write([_live("half_crash", monday, day=back(10), published=back(10))])[1]


def test_weekly_names_unmailed_signals_from_the_past_month(panel):
    P, payload, monday = _week(panel)
    today = P.index[-1].date().isoformat()
    payload["signals"] = [_signal(id="narrow_churn", name="丁", mails=False, lit=[["2020-01-01", today]])]
    body = weekly.compose(P, payload, [], {}, monday, "https://s")[1]
    assert "本周没有新信号" in body and "最近一个月还出现过「丁」" in body


def test_no_weekly_for_a_holiday_week(panel):
    P, payload, monday = _week(panel)
    assert weekly.compose(P, payload, [], {}, monday + pd.Timedelta(days=7), "https://s") is None


def test_weekly_recorded_once_per_week_on_the_weekend(db, panel):
    P, payload, monday = _week(panel)
    day = lambda n: monday + pd.Timedelta(days=n)  # noqa: E731
    go = lambda n, p=payload: weekly.record(db, P, p, [], {}, day(n), SETTINGS)  # noqa: E731
    assert go(4) == 0
    assert go(5, {**payload, "failed_sources": ["x"]}) == 0  # 周六数据没取全，再等等
    missing = lambda kind: {**payload, "signals": [_signal(kind=kind, active=None)]}  # noqa: E731
    assert go(5, missing("main")) == 0  # 有信号还在等数据，同样再等等
    assert go(6, {**payload, "failed_sources": ["x"], "signals": missing("main")["signals"]}) == 1
    assert go(6) == 0 and len(db.scalars(select(SentimentEvent)).all()) == 1


def test_live_record_keeps_every_alert_and_fills_in_results(db, panel):
    old, last = panel.index[-200].date(), panel.index[-1].date()
    db.add_all([SentimentEvent(signal_id="lowvol_neglect", day=old, subject="", body=""),
                SentimentEvent(signal_id="falling_together", day=last, subject="", body=""),
                SentimentEvent(signal_id="falling_together", day=date(2001, 1, 1), subject="", body=""),  # 数据里已没有这一天，也要留着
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
