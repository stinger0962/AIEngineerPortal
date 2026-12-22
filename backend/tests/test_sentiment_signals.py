from datetime import date, datetime
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models.entities import (SentimentDelivery, SentimentEvent, SentimentPoint, SentimentSnapshot,
                                 SentimentSubscriber)
from app.services.sentiment import signals, sources, update

SETTINGS = SimpleNamespace(smtp_host="", smtp_from="", sentiment_public_url="https://s.example.com")


def make_points(n=1500, seed=1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2017-01-02", periods=n)
    data = {}
    market = rng.normal(0, 0.012, n)
    for name in ["all", "sh", "zz1000", *signals.SECTOR_NAMES]:
        data[name] = 3000 * np.exp(np.cumsum(market + rng.normal(0, 0.004, n)))
    data["amt_all"] = rng.uniform(5000, 9000, n)
    data["amt_zz1000"] = data["amt_all"] * 0.2
    data["margin_bal"] = 9000 + np.cumsum(rng.normal(1, 30, n))
    data["margin_trade_share"] = rng.uniform(7, 11, n)
    data["guarantee_ratio"] = rng.uniform(240, 290, n)
    data["cn10y"] = rng.uniform(2, 3, n)
    data["pe_all"] = rng.uniform(14, 20, n)
    for code in sources.ETFS:
        data[f"etf_{code}"] = rng.uniform(100, 500, n)
    wide = pd.DataFrame(data, index=pd.Index([d.date() for d in days], name="day"))
    return wide.stack().rename("value").rename_axis(["day", "series"]).reset_index()[["series", "day", "value"]]


@pytest.fixture(scope="module")
def points():
    return make_points()


@pytest.fixture(scope="module")
def panel(points):
    return signals.build_panel(points)


def test_next_day_data_is_lagged_and_same_day_is_not(points, panel):
    raw = points.pivot(index="day", columns="series", values="value")
    assert panel["margin_bal"].iloc[10] == raw["margin_bal"].iloc[9]
    assert panel["sh"].iloc[10] == raw["sh"].iloc[10]


def test_trailing_incomplete_day_is_dropped(points):
    last = points["day"].max()
    partial = points[~((points["day"] == last) & (points["series"] == "s_it"))]
    assert signals.build_panel(partial).index[-1].date() < last


def test_signals_never_use_future_data(panel):
    full_f, full_d = signals.fragility(panel)["score"], signals.margin_divergence(panel)
    assert full_f.notna().any()
    for cut in (700, 1000, 1300):
        part = panel.iloc[:cut]
        pd.testing.assert_series_equal(signals.fragility(part)["score"], full_f.iloc[:cut])
        pd.testing.assert_series_equal(signals.margin_divergence(part), full_d.iloc[:cut])


def test_margin_divergence_definition():
    n = 400
    price = np.concatenate([np.linspace(100, 200, 300), np.full(100, 190.0)])
    P = pd.DataFrame({"sh": price, "margin_bal": np.arange(n, dtype=float)})
    d = signals.margin_divergence(P)
    assert not d.iloc[:319].any()      # 指数近 20 日仍有新高
    assert d.iloc[319:].all()
    P["margin_bal"] = P["margin_bal"].iloc[::-1].to_numpy()
    assert not signals.margin_divergence(P).any()


def test_onsets_respect_cooldown_from_last_event():
    active = pd.Series([False] * 5 + [True] * 130)
    assert signals.onsets(active) == [5, 65, 125]


def test_forward_outcome_starts_next_close():
    p = pd.Series([100.0, 50.0] + [40.0] * 30 + [60.0] * 40)
    out = signals.forward_outcomes(p)
    assert out["low"].iloc[0] == pytest.approx(-0.2) and out["ret"].iloc[0] == pytest.approx(0.2)
    assert np.isnan(out["ret"].iloc[-61:]).all()


def test_snapshot_is_json_safe(panel):
    import json
    payload = signals.snapshot(panel)
    json.dumps(payload, allow_nan=False)
    assert {len(v) for v in payload["history"].values()} == {len(payload["history"]["day"])}
    assert [s["id"] for s in payload["signals"]] == ["fragility", "margin_divergence"]


def test_index_parser_skips_non_trading_placeholder():
    items = [{"tradeDate": "20260101", "close": 1.0, "tradingValue": None, "peg": None},
             {"tradeDate": "20260105", "close": 10.0, "tradingValue": 5.0, "peg": 15.0}]
    assert sources.parse_index("all", items) == [
        ("all", date(2026, 1, 5), 10.0), ("amt_all", date(2026, 1, 5), 5.0), ("pe_all", date(2026, 1, 5), 15.0)]


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    for model in (SentimentPoint, SentimentSnapshot, SentimentEvent, SentimentSubscriber, SentimentDelivery):
        model.__table__.create(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


def test_upsert_overwrites_revisions(db):
    update.upsert(db, [("sh", date(2026, 1, 5), 1.0)])
    update.upsert(db, [("sh", date(2026, 1, 5), 2.0)])
    assert db.scalars(select(SentimentPoint.value)).all() == [2.0]


def test_first_run_never_creates_events(db, points, monkeypatch):
    monkeypatch.setattr(update, "refresh", lambda *_: [])
    update.upsert(db, points.itertuples(index=False, name=None))
    result = update.run(db, SETTINGS)
    assert result["events"] == 0 and db.get(SentimentSnapshot, "latest") is not None


def _payload(day):
    return {"signals": [{"id": "margin_divergence", "tier": "watch", "name": "名", "summary": "述", "outcome": "果",
                         "firings": [{"day": day}], "record": {"n": 2, "hits": 1, "base_pct": 48}}]}


def test_new_onset_recorded_once_even_if_revised(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    assert update.record_events(db, _payload(days[-1]), days, days[10], SETTINGS) == 1
    assert update.record_events(db, _payload(days[-1]), days, days[10], SETTINGS) == 0
    assert update.record_events(db, _payload(days[-2]), days, days[10], SETTINGS) == 0
    assert db.scalar(select(func.count(SentimentEvent.id))) == 1


def test_old_or_prelaunch_onset_ignored(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    assert update.record_events(db, _payload(days[-10]), days, days[10], SETTINGS) == 0
    assert update.record_events(db, _payload(days[-1]), days, days[-1], SETTINGS) == 0


def test_one_failed_source_does_not_stop_others(db, monkeypatch):
    def index(http, code, start, end):
        if code == "000993":
            raise RuntimeError
        return [(sources.INDEXES[code], date(2026, 1, 5), 1.0)]
    monkeypatch.setattr(sources, "fetch_index", index)
    monkeypatch.setattr(sources, "fetch_margin", lambda *_: [("margin_bal", date(2026, 1, 5), 1.0)])
    monkeypatch.setattr(sources, "fetch_yield", lambda *_: [])
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [("etf_510300", d, 1.0)])
    monkeypatch.setattr(update, "load_etf_seed", lambda *_: None)
    assert update.refresh(db, date(2026, 1, 6)) == ["index:000993"]
    assert update.last_day(db, "margin_bal") == date(2026, 1, 5)
    assert update.last_day(db, "etf_510300") == date(2026, 1, 5)
