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

SETTINGS = SimpleNamespace(sentiment_resend_key="", sentiment_mail_from="", sentiment_public_url="https://s.example.com")


def make_points(n=1500, seed=1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2017-01-02", periods=n)
    data = {}
    market = rng.normal(0, 0.012, n)
    for name in ["all", "sh", "hs300", "zz1000", *signals.SECTOR_NAMES]:
        data[name] = 3000 * np.exp(np.cumsum(market + rng.normal(0, 0.004, n)))
    data["amt_all"] = rng.uniform(5000, 9000, n)
    data["amt_zz1000"] = data["amt_all"] * 0.2
    data["amt_hs300"] = data["amt_all"] * rng.uniform(0.2, 0.3, n)
    data["lhb_amt"] = data["amt_all"] * rng.uniform(0.005, 0.02, n)
    data["cn2y"] = rng.uniform(1, 3, n)
    data["amt_divlv"] = data["amt_all"] * rng.uniform(0.02, 0.05, n)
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


def test_history_shows_next_day_data_on_its_own_date(points, panel):
    raw = points.pivot(index="day", columns="series", values="value")["margin_bal"]
    history = signals.snapshot(panel)["history"]
    assert history["margin"][-1] is None
    assert history["margin"][-2] == round(raw.loc[date.fromisoformat(history["day"][-2])], 0)


def test_firing_window_end_is_a_trading_day(panel):
    days = [d.date().isoformat() for d in panel.index]
    for signal in signals.evaluate(panel):
        for f in signal["firings"]:
            assert days.index(f["end"]) == min(days.index(f["day"]) + signals.HORIZON + 1, len(days) - 1)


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
        for rule in (signals.lowvol_neglect, signals.small_cap_surge, signals.speculative_heat,
                     signals.speculative_exhaustion, signals.defensive_abandoned):
            pd.testing.assert_series_equal(rule(part), rule(panel).iloc[:cut])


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
    assert {s["id"] for s in payload["signals"]} == {"fragility", "margin_divergence", "lowvol_neglect", "small_cap_surge",
                                                     "speculative_heat", "speculative_exhaustion", "defensive_abandoned"}
    scores = [s["score"] for s in payload["signals"]]
    assert scores == sorted(scores, reverse=True)
    assert all(s["mails"] == (s["score"] >= signals.MAIL_SCORE) for s in payload["signals"])


@pytest.mark.parametrize("hits,n,base,expected", [(0, 0, 0.49, 50), (5, 10, 0.5, 50), (3, 3, 0.5, 66), (30, 30, 0.5, 100), (0, 40, 0.5, 0)])
def test_strength_is_shrunk_towards_benchmark(hits, n, base, expected):
    assert signals.strength(hits, n, base) == expected


def test_missing_latest_input_is_unknown_not_inactive(panel):
    P = panel.copy()
    P.loc[P.index[-1], "margin_bal"] = np.nan
    active = {s["id"]: s["active"] for s in signals.evaluate(P)}
    assert active["margin_divergence"] is None and active["fragility"] is not None
    P.loc[P.index[-1], "cn2y"] = np.nan
    active = {s["id"]: s["active"] for s in signals.evaluate(P)}
    assert active["speculative_heat"] is None and active["speculative_exhaustion"] is not None


def test_hit_direction():
    returns = pd.Series([-0.1, 0.0, 0.1])
    assert signals._hits(returns, "ret", 0.0).tolist() == [True, False, False]
    assert signals._hits(returns, "up", 0.0).tolist() == [False, False, True]
    assert signals._hits(returns, "low", -0.08).tolist() == [True, False, False]


def test_hot_list_counts_each_stock_once_and_skips_partial_day():
    def row(day, trade_id, code, buy):
        return {"TRADE_DATE": f"{day} 00:00:00", "TRADE_ID": trade_id, "SECURITY_CODE": code,
                "BILLBOARD_BUY_AMT": buy, "BILLBOARD_SELL_AMT": 1e8}
    items = [row("2026-01-06", 9, "1", 5e8), row("2026-01-06", 7, "1", 2e8), row("2026-01-06", 8, "2", None), row("2026-01-05", 1, "1", 9e8)]
    assert sources.parse_hot_list(items, date(2026, 1, 6)) == [("lhb_amt", date(2026, 1, 6), 4.0)]


def test_hot_list_seed_loads_once(db):
    update.load_hot_list_seed(db)
    count = db.scalar(select(func.count(SentimentPoint.day)))
    update.load_hot_list_seed(db)
    assert count > 5000 and db.scalar(select(func.count(SentimentPoint.day))) == count


def test_single_gap_does_not_mute_margin_divergence():
    P = pd.DataFrame({"sh": np.concatenate([np.linspace(100, 200, 300), np.full(100, 190.0)]), "margin_bal": np.arange(400.0)})
    P.loc[330, "margin_bal"] = np.nan
    assert signals.margin_divergence(P).iloc[340:].all()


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
    monkeypatch.setattr(update, "refresh", lambda *_: {})
    update.upsert(db, points.itertuples(index=False, name=None))
    result = update.run(db, SETTINGS)
    assert result["events"] == 0 and db.get(SentimentSnapshot, "latest") is not None


def _payload(day, mails=True, active=True):
    return {"signals": [{"id": "margin_divergence", "name": "名", "leans": "down", "plain": "述", "rule": "则", "outcome": "跌了", "hindsight": True,
                         "score": 70, "active": active, "mails": mails, "firings": [{"day": day}], "record": {"n": 2, "hits": 1, "base_pct": 48}}]}


def test_email_states_score_benchmark_and_hindsight():
    body = update.email_body(_payload("2026-01-05")["signals"][0], "2026-01-05", "https://s")
    assert "打 70 分" in body and "48%" in body and "看过历史之后" in body


def test_weak_signal_never_mails(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    assert update.record_events(db, _payload(days[-1], mails=False), days, days[10], SETTINGS) == 0


def test_no_mail_while_latest_input_is_missing(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    assert update.record_events(db, _payload(days[-1], active=None), days, days[10], SETTINGS) == 0
    assert update.record_events(db, _payload(days[-1]), days, days[10], SETTINGS) == 1


def test_stale_last_day_is_not_listed_as_a_firing(panel, monkeypatch):
    P = panel.copy()
    fire_last = pd.Series(False, index=P.index)
    fire_last.iloc[-1] = True
    monkeypatch.setattr(signals, "speculative_exhaustion", lambda _: fire_last)
    pick = lambda: next(s for s in signals.evaluate(P) if s["id"] == "speculative_exhaustion")  # noqa: E731
    assert len(pick()["firings"]) == 1
    P.loc[P.index[-1], "lhb_amt"] = np.nan
    assert pick()["firings"] == [] and pick()["active"] is None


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


def _fake_sources(monkeypatch, index):
    monkeypatch.setattr(sources, "fetch_index", index)
    monkeypatch.setattr(sources, "fetch_margin", lambda *_: [("margin_bal", date(2026, 1, 5), 1.0)])
    monkeypatch.setattr(sources, "fetch_yield", lambda *_: [])
    monkeypatch.setattr(update, "load_etf_seed", lambda *_: None)
    monkeypatch.setattr(update, "load_hot_list_seed", lambda *_: None)


def test_index_outage_stops_early_and_other_sources_still_run(db, monkeypatch):
    calls = []
    def index(http, code, start, end):
        calls.append(code)
        raise RuntimeError
    _fake_sources(monkeypatch, index)
    assert list(update.refresh(db, date(2026, 1, 6))) == ["index:000985"]
    assert len(calls) == 1 and update.last_day(db, "margin_bal") == date(2026, 1, 5)


def test_retry_only_requests_indexes_that_are_behind(db, monkeypatch):
    calls, blocked = [], {"000986"}
    def index(http, code, start, end):
        calls.append(code)
        if code in blocked:
            raise RuntimeError
        return [(sources.INDEXES[code], date(2026, 1, 5), 1.0)]
    _fake_sources(monkeypatch, index)
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [("etf_510300", d, 1.0)])
    update.refresh(db, date(2026, 1, 6))
    assert calls == ["000985", "000001", "000300", "000852", "H30269", "000986"]
    calls.clear(); blocked.clear()
    assert not update.refresh(db, date(2026, 1, 6))
    assert calls == ["000985", *sources.SECTORS]
    calls.clear()
    update.refresh(db, date(2026, 1, 6))
    assert calls == ["000985"]


def test_skipped_etf_day_is_backfilled_next_run(db, monkeypatch):
    days = [date(2026, 1, d) for d in (5, 6, 7)]
    _fake_sources(monkeypatch, lambda http, code, s, e: [(sources.INDEXES[code], d, 1.0) for d in days])
    empty = {days[1]}
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [] if d in empty else [("etf_510300", d, 1.0)])
    stored = lambda: set(db.scalars(select(SentimentPoint.day).where(SentimentPoint.series == "etf_510300")))  # noqa: E731
    update.refresh(db, date(2026, 1, 8))
    assert stored() == {days[0], days[2]}
    empty.clear()
    update.refresh(db, date(2026, 1, 8))
    assert stored() == set(days)


def test_empty_index_chunk_is_an_error(monkeypatch):
    monkeypatch.setattr(sources, "_get", lambda *a, **k: {"data": None})
    with pytest.raises(ValueError):
        sources.fetch_index(None, "000985", date(2020, 1, 1), date(2020, 3, 1))
    monkeypatch.setattr(sources, "CSI_PAUSE", 0)
    assert sources.fetch_index(None, "000985", date(2020, 1, 1), date(2020, 1, 3)) == []


@pytest.mark.parametrize("day, name", [("2026-12-21", "大雪"), ("2026-12-22", "冬至"), ("2027-01-04", "冬至"), ("2027-01-05", "小寒"), ("2027-03-20", "惊蛰"), ("2027-03-21", "春分"), ("2028-02-04", "立春")])
def test_solar_term_changes_on_the_beijing_day(day, name):
    from app.services.sentiment.season import term_on
    assert term_on(date.fromisoformat(day))[0] == name
