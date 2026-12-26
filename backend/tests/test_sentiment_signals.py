from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models.entities import (SentimentDelivery, SentimentEvent, SentimentPoint, SentimentSnapshot,
                                 SentimentStockDay, SentimentSubscriber)
from app.services.sentiment import chase, signals, sources, update

SETTINGS = SimpleNamespace(sentiment_resend_key="", sentiment_mail_from="", sentiment_public_url="https://s.example.com")


def make_points(n=1500, seed=1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2017-01-02", periods=n)
    data = {}
    market = rng.normal(0, 0.012, n)
    for name in ["all", "sh", "hs300", "zz1000", "zz2000", *signals.SECTOR_NAMES]:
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
    data["down5"] = rng.uniform(0, 52, n)
    data["chase_made"] = rng.integers(10, 900, n)
    data["chase_lost"] = np.floor(data["chase_made"] * rng.uniform(0.2, 0.9, n))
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
    for signal in signals.evaluate(panel)[0]:
        for f in signal["firings"]:
            assert days.index(f["end"]) == min(days.index(f["day"]) + signals.HORIZON + 1, len(days) - 1)


def test_trailing_incomplete_day_is_dropped(points):
    last = points["day"].max()
    partial = points[~((points["day"] == last) & (points["series"] == "s_it"))]
    assert signals.build_panel(partial).index[-1].date() < last


def test_signals_never_use_future_data(panel):
    full_f, full = signals.fragility(panel)["score"], signals.lanes(panel)
    assert full_f.notna().any()
    for cut in (700, 1000, 1300):
        part = panel.iloc[:cut]
        pd.testing.assert_series_equal(signals.fragility(part)["score"], full_f.iloc[:cut])
        for key, active in signals.lanes(part).items():
            pd.testing.assert_series_equal(active, full[key].iloc[:cut])


def test_margin_divergence_needs_a_wide_gap():
    n = 400
    P = pd.DataFrame({"sh": np.concatenate([np.linspace(100, 200, 300), np.full(100, 188.0)]), "margin_bal": np.arange(n, dtype=float)})
    d = signals.margin_divergence(P)
    assert not d.iloc[:300].any() and d.iloc[300:].all()
    assert not signals.margin_divergence(P.assign(sh=P["sh"].replace(188.0, 192.0))).any()  # 只差 4%
    assert not signals.margin_divergence(P.assign(margin_bal=P["margin_bal"].iloc[::-1].to_numpy())).any()


def test_path_measures_the_whole_way_not_the_end():
    # T+1 收盘 100，先涨到 105，再跌到 89.25，最后回到 104
    p = pd.Series([50.0, 100.0, 102.0, 105.0, 95.0, 89.25] + [104.0] * 60)
    row = signals.settle(signals.paths(p, "down").iloc[0])
    assert row == {"swing": 15.0, "early": 5.0, "net": 10.8, "turn_day": 2, "hit": True}
    up = signals.settle(signals.paths(10000 / p, "up").iloc[0])
    assert up["hit"] and up["turn_day"] == 2 and up["early"] == 4.8 and up["swing"] == 17.6
    assert signals.settle(signals.paths(p, "down").iloc[-60])["hit"] is None


def test_combo_counts_only_topping_signals_within_a_month():
    days = pd.bdate_range("2026-01-01", periods=60)
    def lane(at):
        return pd.Series([i == at for i in range(60)], index=days)
    active = {k: lane(-1) for k in signals.lanes(signals.build_panel(make_points(700)))}
    active.update(lowvol_neglect=lane(5), narrow_churn=lane(10), froth_crack=lane(20), half_crash=lane(20),
                  volume_stall=lane(10), small_cap_ebb=lane(10))  # 见底的和试用的都不算
    count = signals.lit_count(active)
    assert count.iloc[20] == 3 and count.iloc[24] == 3 and count.iloc[25] == 2 and count.iloc[40] == 0


def test_falling_together_needs_depth_and_every_sector(panel):
    P = panel.copy()
    rng = np.random.default_rng(3)
    calm, crash = len(P) - 25, 25
    shock = np.r_[np.zeros(calm), np.full(crash, -0.02)]
    P["all"] = 100 * np.exp(np.cumsum(rng.normal(0, 0.005, len(P)) + shock))
    moves = np.log(P["all"]).diff().fillna(0)
    for name in signals.SECTOR_NAMES:
        own = rng.normal(0, 0.02, len(P))
        own[calm:] = 0  # 平时各走各的，最后一起跌
        P[name] = 100 * np.exp((moves + own).cumsum())
    assert signals.falling_together(P).iloc[-1]
    apart = P.copy()
    apart[signals.SECTOR_NAMES] = 100 * np.exp(rng.normal(0, 0.02, (len(P), 10)).cumsum(axis=0))
    assert not signals.falling_together(apart).iloc[-1]  # 跌得一样深，但行业没有一起跌
    P["all"] = P["all"].iloc[0]
    assert not signals.falling_together(P).any()


def test_half_crash_needs_more_than_half_the_stocks(panel):
    P = panel.copy()
    P["down5"] = 0.0
    P.iloc[[700, 800, 900], P.columns.get_loc("down5")] = [50.0, 50.1, np.nan]
    assert list(np.flatnonzero(signals.lanes(P)["half_crash"])) == [800]
    P.iloc[-1, P.columns.get_loc("down5")] = np.nan  # 当天的家数还没公布
    assert _active(P)["half_crash"] is None and _active(P)["falling_together"] is not None


def test_half_crash_counts_the_days_its_cooldown_left_out(panel):
    P = panel.copy()
    P["down5"], P["all"] = 0.0, 100.0
    at = P.index.get_loc(P.index[P.index >= signals.OUT_OF_SAMPLE][0])
    P.iloc[[at - 5, at, at + 20, at + 59, at + 60, len(P) - 3], P.columns.get_loc("down5")] = 60.0
    P.iloc[at + 85:, P.columns.get_loc("all")] = 120.0  # 只有后三次等到了大涨
    entries = {s["id"]: s for s in signals.evaluate(P)[0]}
    # at-5 是 2019 年以前那次；at、at+20 离它不满 60 天；at+59 另算一次；at+60 又不满；最后一次还没有结果
    assert entries["half_crash"]["again"] == {"days": 3, "misses": 2, "last": P.index[-3].date().isoformat()} and entries["half_crash"]["record"]["n"] == 1
    assert [k for k, s in entries.items() if "again" in s] == ["half_crash"]


def _trending(n=900):
    """缓慢上涨、各项成交额不变的行情，三个试用信号都不该亮。"""
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2020-01-01", periods=n)
    base = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.002, n)))
    return pd.DataFrame({"all": base, "hs300": base * np.exp(rng.normal(0, 0.002, n)), "zz2000": base * np.exp(rng.normal(0, 0.002, n)),
                         "amt_all": 100 * np.exp(rng.normal(0, 0.02, n)), "amt_zz1000": 20 * np.exp(rng.normal(0, 0.02, n))}, index=days)


def test_volume_stall_needs_heavy_trading_without_gains_near_the_high():
    P = _trending()
    P.iloc[-15:, P.columns.get_loc("amt_all")] *= 2
    assert signals.volume_stall(P).iloc[-1]
    fallen = P.copy()
    fallen.iloc[-1, fallen.columns.get_loc("all")] *= 0.8
    assert not signals.volume_stall(fallen).iloc[-1]  # 离一年高点太远


def test_small_cap_ebb_needs_a_crowd_that_is_leaving():
    P = _trending()
    P.iloc[-25:-5, P.columns.get_loc("amt_zz1000")] *= 1.5
    assert not signals.small_cap_ebb(P).iloc[-8]  # 还在往里挤
    assert signals.small_cap_ebb(P).iloc[-1]
    P.iloc[-1, P.columns.get_loc("all")] *= 0.9
    assert not signals.small_cap_ebb(P).iloc[-1]  # 大盘已经跌下来


def test_small_cap_rout_needs_a_fallen_market_and_small_caps_falling_further():
    P = _trending()
    drop = np.exp(np.r_[np.zeros(len(P) - 20), np.cumsum(np.full(20, -0.006))])
    level = P.assign(**{k: P[k] * drop for k in ("all", "hs300", "zz2000")})
    level["zz2000"] = level["hs300"]
    assert not signals.small_cap_rout(level).iloc[-1]  # 跌得一样多
    assert signals.small_cap_rout(level.assign(zz2000=level["zz2000"] * drop)).iloc[-1]
    assert not signals.small_cap_rout(P.assign(zz2000=P["zz2000"] * drop)).iloc[-1]  # 大盘没跌


def test_chase_wins_needs_most_entries_ahead_and_a_market_near_its_high():
    P = _trending().assign(chase_made=60.0, chase_lost=20.0)
    assert signals.chase_wins(P).iloc[-1]  # 正好三分之一也算
    assert not signals.chase_wins(P.assign(chase_lost=21.0)).iloc[-1]
    assert not signals.chase_wins(P.assign(chase_made=19.0, chase_lost=0.0)).iloc[-1]  # 笔数太少
    top = P["all"].iloc[-120:].max()
    P.iloc[-1, P.columns.get_loc("all")] = 0.951 * top
    assert signals.chase_wins(P).iloc[-1]
    P.iloc[-1, P.columns.get_loc("all")] = 0.949 * top
    assert not signals.chase_wins(P).iloc[-1]  # 大盘已经跌下来


def test_chase_wins_waits_for_the_stock_list_and_shows_the_older_record(points, panel):
    assert panel["chase_lost"].iloc[10] == points[(points["series"] == "chase_lost")]["value"].iloc[10]  # 当天收盘后就有，不滞后
    last = points["day"].max()
    P = signals.build_panel(points[~(points["series"].isin(["chase_made", "chase_lost"]) & (points["day"] == last))])
    before, after = ({s["id"]: s for s in signals.evaluate(x)[0]} for x in (panel, P))
    assert before["chase_wins"]["active"] is not None and after["chase_wins"]["active"] is None
    assert [s for k, s in before.items() if k != "chase_wins"] == [s for k, s in after.items() if k != "chase_wins"]
    assert [k for k, s in after.items() if "older" in s] == ["chase_wins"] and after["chase_wins"]["older"]["n"] == 11


def _moves(n=chase.WINDOW, **stocks):
    """每只股票给一串涨跌幅，None 是当天没成交。"""
    days = [d.date() for d in pd.bdate_range("2026-01-05", periods=n)]
    return [(day, {code: v[i] for code, v in stocks.items() if v[i] is not None}) for i, day in enumerate(days)]


def test_chase_counts_every_new_high_and_which_are_under_water():
    n = chase.WINDOW
    up = [1.0] * n  # 天天新高，之前 20 天记了 20 笔，都赚着
    top = [1.0] * (n - 5) + [-1.0] * 5  # 倒数第 6 天见顶：今天之前的 20 天里有 16 天新高，连跌 5 天（含今天）后，最后 6 笔亏着
    late = [None] * 60 + [1.0] * (n - 60)  # 成交不满 96 天，不算
    halted = [1.0] * (n - 1) + [None]  # 今天停牌，不算
    down = [-1.0] * n
    day = _moves(up=up, top=top, late=late, halted=halted, down=down)[-1][0]
    assert chase.tally(_moves(up=up)) == [(day, 20, 0)]
    assert chase.tally(_moves(top=top)) == [(day, 16, 6)]
    assert chase.tally(_moves(up=up, top=top, late=late, halted=halted, down=down)) == [(day, 36, 6)]
    # 今天创的新高不记：连跌到昨天、今天一天涨回新高，前面没有笔数
    assert chase.tally(_moves(back=[-0.1] * (n - 1) + [50.0])) == [(day, 0, 0)]
    # 涨跌一圈回到买入价，连乘的尾差不能算成亏
    even = [1.0] * (n - 4) + [20.0, -50 / 3, 20.0, -50 / 3]
    assert chase.tally(_moves(even=[round(v, 4) for v in even])) == [(day, 19, 2)]
    assert chase.tally(_moves(n - 1, up=up)) == []  # 数据不够长
    assert chase.unpack(chase.pack({"000001": 1.25})) == {"000001": 1.25}


def test_chase_matches_a_plain_recount():
    rng = np.random.default_rng(3)
    n, stocks = 170, 40
    moves = rng.normal(0.1, 2, (n, stocks)).round(4)
    gone = rng.random((n, stocks)) < 0.1
    days = _moves(n, **{f"s{k}": [None if g else float(m) for m, g in zip(moves[:, k], gone[:, k])] for k in range(stocks)})
    got = chase.tally(days)
    price = pd.DataFrame(np.where(gone, 0, moves) / 100 + 1).cumprod().where(~gone)
    fresh = price >= 0.9999 * price.rolling(120, min_periods=96).max()
    for i in range(chase.WINDOW - 1, n):
        pairs = [(k, b) for b in range(i - 20, i) for k in range(stocks) if fresh.iloc[b, k] and not gone[i, k]]
        assert got[i - chase.WINDOW + 1] == (days[i][0], len(pairs), sum(price.iloc[i, k] < price.iloc[b, k] for k, b in pairs))
    assert sum(made for _, made, _ in got) > 100
    assert chase.tally(days[-chase.WINDOW:]) == got[-1:]  # 只留最近这么多天，结果不变


def test_trial_signals_stay_out_of_everything_else(panel, monkeypatch):
    trial = {s["id"] for s in signals.SIGNALS if s["kind"] == "trial"}
    assert trial == {"volume_stall", "small_cap_ebb", "chase_wins", "small_cap_rout"}
    assert not any(signals.SPECS[key]["mails"] for key in trial)
    normal, table = signals.evaluate(panel)
    lanes = signals.lanes
    monkeypatch.setattr(signals, "lanes", lambda P: {k: (pd.Series(True, index=P.index) if k in trial else a) for k, a in lanes(P).items()})
    loud, loud_table = signals.evaluate(panel)
    assert table == loud_table and [s for s in normal if s["id"] not in trial] == [s for s in loud if s["id"] not in trial]


def test_trial_record_starts_after_the_trial_does(panel, monkeypatch):
    def tally(since):
        monkeypatch.setitem(signals.SPECS["volume_stall"], "since", since)
        return next(s for s in signals.evaluate(panel)[0] if s["id"] == "volume_stall")
    whole = tally("2000-01-01")
    first = whole["firings"][0]["day"]
    assert whole["trial"]["seen"] == len(whole["firings"]) and whole["trial"]["n"] == whole["record"]["n"] + whole["earlier"]["n"]
    assert tally(first)["trial"]["seen"] == len(whole["firings"]) - 1  # 开始当天的不算
    assert tally("2099-01-01")["trial"] == {"since": "2099-01-01", "seen": 0, "n": 0, "hits": 0}


def test_missing_small_cap_index_only_silences_its_own_signal(points):
    P = signals.build_panel(points[~points["series"].isin(["zz2000", "amt_zz2000"])])
    entries = {s["id"]: s for s in signals.snapshot(P)["signals"]}
    assert entries["small_cap_rout"]["active"] is None and not entries["small_cap_rout"]["firings"]
    assert entries["volume_stall"]["active"] is not None and entries["top_combo"]["active"] is not None


def test_early_record_starts_when_its_data_does(points):
    first = points["day"].min()  # 官网在请求的起始日补的占位行
    late = points[~((points["series"] == "zz2000") & (points["day"] < date(2018, 3, 1)) & (points["day"] != first))]
    entries = {s["id"]: s for s in signals.evaluate(signals.build_panel(late))[0]}
    assert entries["small_cap_rout"]["earlier"]["from"] == 2018 and entries["volume_stall"]["earlier"]["from"] == 2017
    hit = signals.paths(signals.build_panel(late)["all"], "up")["swing"].loc["2018"] >= signals.BIG
    assert entries["small_cap_rout"]["earlier"]["base_pct"] == round(100 * float(hit.mean()))


def test_lit_spans():
    days = pd.bdate_range("2026-01-05", periods=6)
    assert signals._spans(pd.Series([True, True, False, True, False, True], index=days)) == [
        ["2026-01-05", "2026-01-06"], ["2026-01-08", "2026-01-08"], ["2026-01-12", "2026-01-12"]]


def test_onsets_respect_cooldown_from_last_event():
    active = pd.Series([False] * 5 + [True] * 130)
    assert signals.onsets(active) == [5, 65, 125]


def test_outcome_starts_next_close():
    p = pd.Series([100.0, 50.0] + [40.0] * 30 + [60.0] * 40)
    assert signals.paths(p, "down")["swing"].iloc[0] == pytest.approx(20)  # 从次日的 50 跌到 40，不含当天的 100
    assert signals.paths(p, "up")["swing"].iloc[0] == pytest.approx(50)
    assert signals.paths(p, "down")["swing"].iloc[-61:].isna().all()


def test_snapshot_is_json_safe(panel):
    import json
    payload = signals.snapshot(panel)
    json.dumps(payload, allow_nan=False)
    assert {len(v) for v in payload["history"].values()} == {len(payload["history"]["day"])}
    assert [s["id"] for s in payload["signals"]] == [s["id"] for s in signals.SIGNALS]
    assert {s["id"] for s in payload["signals"] if s["kind"] != "combo"} == set(signals.lanes(panel))
    assert [r["count"] for r in payload["together"]] == [0, 1, 2, 3]
    for s in payload["signals"]:
        settled = [f for f in s["firings"] if f["hit"] is not None]
        assert s["record"]["n"] + s["earlier"]["n"] == len(settled) and s["record"]["hits"] + s["earlier"]["hits"] == sum(f["hit"] for f in settled)


def _active(P):
    return {s["id"]: s["active"] for s in signals.evaluate(P)[0]}


def test_missing_latest_input_is_unknown_not_inactive(panel, monkeypatch):
    P = panel.copy()
    P.loc[P.index[-1], "margin_bal"] = np.nan
    active = _active(P)
    assert active["margin_divergence"] is None and active["margin_absorbed"] is None and active["half_crash"] is not None
    P.loc[P.index[-1], "cn2y"] = np.nan
    assert _active(P)["speculative_heat"] is None and _active(P)["froth_crack"] is not None
    # 缺数据的那几天不能拿旧值推算，灯和组合都不能亮
    held = signals.lanes(P.assign(margin_bal=P["margin_bal"].where(P.index < P.index[-3])))
    assert not held["margin_divergence"].iloc[-3:].any() and not held["margin_absorbed"].iloc[-3:].any()
    # 组合信号：凑不够三种时不能说没有，已经够了就不受缺数据影响
    monkeypatch.setattr(signals, "lit_count", lambda _: pd.Series(2, index=P.index))
    assert _active(P)["top_combo"] is None
    monkeypatch.setattr(signals, "lit_count", lambda _: pd.Series(3, index=P.index))
    assert _active(P)["top_combo"] is True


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


def _counts(monkeypatch, replies):
    asked = []
    def get(http, url, params, headers=None):
        asked.append(params["filter"])
        return replies[len(asked) - 1]
    monkeypatch.setattr(sources, "_get", get)
    return asked


def test_share_of_falling_stocks_leaves_beijing_out(monkeypatch):
    asked = _counts(monkeypatch, [{"code": 0, "result": {"count": 5000}}, {"code": 0, "result": {"count": 2600}}])
    day = date(2026, 1, 5)
    assert sources.fetch_breadth(None, day) == [("stocks", day, 5000), ("down5", day, 52.0)]
    assert all("(TRADE_DATE='2026-01-05')" in f and '(TRADE_MARKET<>"069001017")' in f for f in asked)
    assert "CHANGE_RATE" not in asked[0] and asked[1].endswith("(CHANGE_RATE<-5)")


def test_share_of_falling_stocks_tells_zero_from_unpublished_and_broken(monkeypatch):
    day, empty = date(2026, 1, 5), {"code": 9201, "result": None}
    _counts(monkeypatch, [{"code": 0, "result": {"count": 5000}}, empty])
    assert sources.fetch_breadth(None, day)[1] == ("down5", day, 0.0)  # 一只都没跌这么多
    _counts(monkeypatch, [empty])
    assert sources.fetch_breadth(None, day) == []  # 当天的还没公布
    _counts(monkeypatch, [{"code": 0, "result": {"count": 5000}}, {"code": 9501, "result": None}])
    with pytest.raises(ValueError):  # 接口报错，不能当成没有股票下跌
        sources.fetch_breadth(None, day)


def _list(monkeypatch, *pages, count=None):
    data = [[{"SECURITY_CODE": c, "SECURITY_NAME_ABBR": name, "CHANGE_RATE": move} for c, name, move in page] for page in pages]
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)
    monkeypatch.setattr(sources, "_get", lambda http, url, params: {"result": {
        "pages": len(data), "count": count or sum(map(len, data)), "data": data[params["pageNumber"] - 1]}})


def test_stock_moves_leave_out_halted_and_special_stocks(monkeypatch):
    day = date(2026, 1, 5)
    _list(monkeypatch, [("000001", "平安银行", 1.23456), ("000002", "停牌的", 0.0), ("000004", "*ST某某", 5.0)], [("600001", "退市某某", -9.0), ("600002", None, -2.0), ("600003", "新的", None)])
    assert sources.fetch_moves(None, day) == (6, {"000001": 1.2346, "600002": -2.0})
    _list(monkeypatch, [("000001", "平安银行", 1.0)], count=2)
    with pytest.raises(ValueError):  # 翻页期间名单变了
        sources.fetch_moves(None, day)
    monkeypatch.setattr(sources, "_get", lambda *a: {"code": 9201, "result": None})
    assert sources.fetch_moves(None, day) == (0, {})
    monkeypatch.setattr(sources, "_get", lambda *a: {"code": 9501, "result": None})
    with pytest.raises(ValueError):
        sources.fetch_moves(None, day)


def test_chase_fills_in_waits_for_gaps_and_never_fails_the_run(db, monkeypatch):
    days = [d.date() for d in pd.bdate_range("2026-01-05", periods=update.STOCK_DAYS + 5)]
    _fake_sources(monkeypatch, lambda http, code, s, e: [(sources.INDEXES[code], d, 1.0) for d in days])
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda *_: [])
    monkeypatch.setattr(update, "DAYS_PER_RUN", 60)
    asked, broken, listed = [], set(), {}
    def moves(http, day):
        asked.append(day)
        if day in broken:
            raise ValueError
        i = days.index(day)
        return listed.get(day, 5000), {"000001": 1.0, "000002": 1.0 if i < len(days) - 7 else -3.0}
    monkeypatch.setattr(sources, "fetch_moves", moves)
    stored = lambda: set(db.scalars(select(SentimentStockDay.day)))  # noqa: E731
    made = lambda: dict(db.execute(select(SentimentPoint.day, SentimentPoint.value).where(SentimentPoint.series == "chase_made")).all())  # noqa: E731
    lost = lambda: dict(db.execute(select(SentimentPoint.day, SentimentPoint.value).where(SentimentPoint.series == "chase_lost")).all())  # noqa: E731
    update.upsert(db, [("stocks", days[0], 5000), ("chase_made", days[-8], 7), ("chase_lost", days[-8], 7)])
    assert not update.refresh(db, days[-3]) and asked == days[-3:-63:-1] and set(made()) == {days[-8]}
    for _ in range(3):
        asked.clear()
        update.refresh(db, days[-3])
    assert asked[0] == days[-3] and stored() == set(days[-3 - update.STOCK_DAYS + 1:-2])  # 每次先重取最后一天
    # 第二只股票从 days[-7] 起天天跌 3%：头一天前面 20 笔全都还没跌破多少，之后亏着的越来越多
    right = {d: (m, x) for d, m, x in chase.tally((d, moves(None, d)[1]) for d in days[-3 - update.STOCK_DAYS + 1:-2])}
    assert set(made()) == set(days[-8:-2]) and {d: (made()[d], lost()[d]) for d in made()} == {d: right[d] for d in made()}  # 更早的不动
    assert lost()[days[-8]] == 0 and lost()[days[-3]] > lost()[days[-7]] > 0
    # 倒数第二天取不到：不算失败，最后一天先存着，等补齐了一起算；没公布完的名单不要
    broken.add(days[-2]); asked.clear()
    assert not update.refresh(db, days[-1]) and asked == [days[-1], days[-2]] and days[-1] in stored() and max(made()) == days[-3]
    broken.clear(); listed[days[-2]] = 3000
    update.refresh(db, days[-1])
    assert days[-2] not in stored() and max(made()) == days[-3]
    listed.clear()
    update.refresh(db, days[-1])
    assert max(made()) == days[-1] and days[-2] in made() and min(stored()) == days[-update.STOCK_DAYS]


def test_slow_stock_list_leaves_time_for_everything_else(db, monkeypatch):
    days = [d.date() for d in pd.bdate_range("2026-01-05", periods=30)]
    update.upsert(db, [("all", d, 1.0) for d in days])
    clock = [0.0]
    monkeypatch.setattr(update.time, "monotonic", lambda: clock[0])
    def moves(http, day):
        clock[0] += 200
        return 5000, {"000001": 1.0}
    monkeypatch.setattr(sources, "fetch_moves", moves)
    update.refresh_moves(db, None, days[-1])
    assert set(db.scalars(select(SentimentStockDay.day))) == set(days[-3:])


def test_chase_seed_fills_only_what_is_missing(db):
    update.upsert(db, [("chase_made", date(2020, 6, 1), 1), ("chase_lost", date(2020, 6, 1), 1)])
    for _ in range(2):
        update.load_chase_seed(db)
        rows = db.execute(select(SentimentPoint.series, SentimentPoint.day, SentimentPoint.value)).all()
        made, lost = ({d: v for s, d, v in rows if s == name} for name in ("chase_made", "chase_lost"))
        assert len(rows) == 2 * len(made) and set(made) == set(lost) and len(made) > 1900
    assert made.pop(date(2020, 6, 1)) == lost.pop(date(2020, 6, 1)) == 1  # 已有的不覆盖
    assert all(0 <= lost[d] <= made[d] for d in made) and min(made) < date(2018, 9, 1)
    cheap = {d for d in made if made[d] >= 20 and 3 * lost[d] <= made[d]}
    # 2019 年以来出现过的八次
    assert {date(2019, 2, 18), date(2019, 12, 16), date(2020, 6, 30), date(2021, 1, 4), date(2024, 9, 27), date(2025, 2, 21),
            date(2026, 1, 9), date(2026, 5, 7)} <= cheap
    assert len(cheap) < len(made) / 5


def test_breadth_seed_loads_once(db):
    update.load_breadth_seed(db)
    stored = dict(db.execute(select(SentimentPoint.day, SentimentPoint.value).where(SentimentPoint.series == "down5")).all())
    update.load_breadth_seed(db)
    assert db.scalar(select(func.count(SentimentPoint.day))) == 2 * len(stored) and len(stored) > 2000
    assert min(stored) == date(2018, 1, 2) and all(0 <= v <= 100 for v in stored.values())
    assert sorted(d for d, v in stored.items() if v > 50 and d.year == 2019) == [date(2019, 3, 8), date(2019, 5, 6)]


def test_breadth_catches_up_and_waits_for_the_full_list(db, monkeypatch):
    days = [date(2026, 1, d) for d in (5, 6, 7, 8)]
    _fake_sources(monkeypatch, lambda http, code, s, e: [(sources.INDEXES[code], d, 1.0) for d in days])
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [("etf_510300", d, 1.0)])
    update.upsert(db, [("stocks", days[0], 5000), ("down5", days[0], 1.0)])
    counts, asked = {days[0]: 5000, days[1]: 5010, days[2]: 0, days[3]: 3000}, []
    def breadth(http, d):
        asked.append(d)
        return [("stocks", d, counts[d]), ("down5", d, 9.0)] if counts[d] else []
    monkeypatch.setattr(sources, "fetch_breadth", breadth)
    stored = lambda: dict(db.execute(select(SentimentPoint.day, SentimentPoint.value).where(SentimentPoint.series == "down5")).all())  # noqa: E731
    assert not update.refresh(db, days[3])  # 还没公布不算失败，不触发重试
    assert stored() == {days[0]: 9.0, days[1]: 9.0}  # 最后一天重取一次；只公布了一部分的不入库
    counts.update({days[2]: 5010, days[3]: 5011}); asked.clear()
    update.refresh(db, days[3])
    assert asked == days[1:] and set(stored()) == set(days)


def test_breadth_outage_is_reported(db, monkeypatch):
    _fake_sources(monkeypatch, lambda http, code, s, e: [(sources.INDEXES[code], date(2026, 1, 5), 1.0)])
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [("etf_510300", d, 1.0)])
    def broken(http, d):
        raise ValueError
    monkeypatch.setattr(sources, "fetch_breadth", broken)
    assert list(update.refresh(db, date(2026, 1, 6))) == ["breadth"]


def test_single_gap_does_not_mute_margin_divergence():
    P = pd.DataFrame({"sh": np.concatenate([np.linspace(100, 200, 300), np.full(100, 188.0)]), "margin_bal": np.arange(400.0)})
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
    for model in (SentimentPoint, SentimentStockDay, SentimentSnapshot, SentimentEvent, SentimentSubscriber, SentimentDelivery):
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
    tally = {"n": 8, "hits": 7, "base_pct": 44}
    lane = {"id": "froth_crack", "name": "旁", "leans": "down", "kind": "lane", "active": True, "mails": False, "firings": [{"day": day}], "lit": [[day, day]]}
    return {"signals": [{"id": "lowvol_neglect", "name": "名", "leans": "down", "kind": "main", "plain": "述", "rule": "则", "active": active, "mails": mails,
                         "firings": [{"day": day}], "lit": [[day, day]], "record": tally, "earlier": {"n": 6, "hits": 5, "base_pct": 54, "from": 2006},
                         "temper": {"since": 2019, "hits": 7, "ahead": 4, "leads": True, "turn_day": 14, "worst": 22.6}}, lane]}


def test_email_states_benchmark_temper_and_companions():
    body = update.email_body(_payload("2026-01-05")["signals"][0], "2026-01-05", "https://s", ["旁"])
    assert "8 次里，命中 7 次" in body and "44%" in body and "54%" in body
    assert "2019 年以来命中的 7 次里，一半以上在 14 个交易日内掉头下跌，有 4 次先涨了 3% 以上。连落空的也算上，2006 年以来涨得最多的一次，三个月里涨了 22.6%。" in body
    assert "（88%）" in body and "「旁」" in body


def test_email_dates_the_earlier_record_and_owns_up_to_uncounted_days():
    signal = _payload("2026-01-05")["signals"][0]
    assert "2006 到 2018 年的 6 次里" in update.email_body(signal, "2026-01-05", "https://s", [])
    signal["earlier"]["from"], signal["again"] = 2018, {"days": 7, "misses": 3, "last": "2026-01-05"}
    body = update.email_body(signal, "2026-01-05", "https://s", [])
    assert "\n2018 年的 6 次里" in body and "\n另有 7 天也达到条件，离上一次不满三个月，没有计入。这 7 天里命中 4 天，落空 3 天。\n" in body
    assert "三个月内再出现，不另发邮件。" in body and "一直持续" not in body
    signal["again"].update(days=0, misses=0)
    assert "另有" not in update.email_body(signal, "2026-01-05", "https://s", [])


def test_email_says_so_only_when_the_signal_comes_early():
    signal = _payload("2026-01-05")["signals"][0]
    assert "这个信号偏早，大盘往往先涨一段才跌。" in update.email_body(signal, "2026-01-05", "https://s", [])
    signal["temper"].update(leads=False, ahead=0)
    body = update.email_body(signal, "2026-01-05", "https://s", [])
    assert "偏早" not in body and "回撤未必马上来" in body and "没有一次先涨 3% 以上" in body


def test_early_means_most_hits_first_went_the_other_way():
    def hits(*early, year=2020, hit=True):
        return [{"day": f"{year}-01-{i + 1:02d}", "hit": hit, "early": e, "turn_day": i} for i, e in enumerate(early)]
    half = signals._temper(hits(3, 3, 3, 0, 0, 0), 2006, 9.99)
    assert half == {"since": 2019, "hits": 6, "ahead": 3, "leads": False, "turn_day": 2, "worst": 10.0}
    assert signals._temper(hits(3, 3, 3, 2.9, 0), 2006, 1)["leads"]
    assert signals._temper(hits(9, 9, 9, year=2010) + hits(0, 0, 0, 0, 0), 2006, 1)["ahead"] == 0  # 2019 年以来够 5 次，不看更早的
    assert signals._temper(hits(9, 9, 9, year=2010) + hits(0, 0, 0, 0), 2010, 1) | {"turn_day": 0} == {"since": 2010, "hits": 7, "ahead": 3, "leads": False, "turn_day": 0, "worst": 1}
    assert signals._temper(hits(0), 2006, 1)["turn_day"] == 1  # 次日就掉头，写成 1 个交易日内
    assert signals._temper(hits(9, 9, hit=False), 2006, 1) is None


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
    monkeypatch.setattr(signals, "froth_crack", lambda _: fire_last)
    pick = lambda: next(s for s in signals.evaluate(P)[0] if s["id"] == "froth_crack")  # noqa: E731
    assert len(pick()["firings"]) == 1
    P.loc[P.index[-1], "lhb_amt"] = np.nan
    assert pick()["firings"] == [] and pick()["active"] is None


def test_new_onset_recorded_once_even_if_revised(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    assert update.record_events(db, _payload(days[-1]), days, days[10], SETTINGS) == 1
    assert update.record_events(db, _payload(days[-1]), days, days[10], SETTINGS) == 0
    assert update.record_events(db, _payload(days[-2]), days, days[10], SETTINGS) == 0
    event = db.scalars(select(SentimentEvent)).one()  # 不单独提醒的那种不记
    assert event.signal_id == "lowvol_neglect" and "「旁」" in event.body


def test_one_day_signal_mails_unless_already_mailed(db):
    """离上一次计数不满三个月，但那次在上线前、没人收到过提醒：照样要发，之后三个月内不再发。"""
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    def payload(counted, last):
        p = _payload(counted)
        p["signals"][0]["again"] = {"days": 7, "misses": 3, "last": last}
        return p
    go = lambda p, upto: update.record_events(db, p, days[:upto], days[30], SETTINGS)  # noqa: E731
    assert go(payload(days[20], days[20]), 50) == 0
    assert go(payload(days[20], days[45]), 50) == 0  # 数据来得太晚，不再补发
    assert go(payload(days[20], days[48]), 50) == 1
    event = db.scalars(select(SentimentEvent)).one()
    assert event.day.isoformat() == days[48] and event.subject.endswith("「名」信号再次出现")
    then = date.fromisoformat(days[20])
    assert f"这次离 {then.month} 月 {then.day} 日那次不满三个月，没有另计次数。2019 年以来，像这样没有另计的有 7 天，命中 4 天，落空 3 天，平时的概率是 44%。\n计入次数的，2019 年以来" in event.body
    assert "另有" not in event.body
    assert go(payload(days[20], days[60]), 62) == 0 and go(payload(days[68], days[68]), 70) == 0


def test_repeat_near_the_end_of_the_cooldown_is_not_mailed_late(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=80)]
    db.add(SentimentEvent(signal_id="lowvol_neglect", day=date.fromisoformat(days[5]), subject="", body=""))
    db.commit()
    def go(gap, wait):
        p = _payload(days[5] if gap < 60 else days[5 + gap])
        p["signals"][0]["again"] = {"days": 7, "misses": 3, "last": days[5 + gap]}
        return update.record_events(db, p, days[:6 + gap + wait], days[0], SETTINGS)
    assert [go(gap, wait) for gap in (58, 59) for wait in (0, 1, 2)] == [0] * 6
    assert go(60, 0) == 1


def test_repeat_is_only_said_within_three_months():
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    signal = {**_payload(days[2])["signals"][0], "again": {"days": 7, "misses": 0, "last": days[2]}}
    assert signals.repeat(signal, days[61], days).endswith("像这样没有另计的有 7 天，命中 7 天，平时的概率是 44%。")
    assert signals.repeat(signal, days[62], days) is None  # 提醒过的那天后来修订掉了


def test_newly_counted_day_wins_over_a_repeat_right_after(db):
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=70)]
    p = _payload(days[-2])
    p["signals"][0]["again"] = {"days": 7, "misses": 3, "last": days[-1]}
    assert update.record_events(db, p, days, days[10], SETTINGS) == 1
    event = db.scalars(select(SentimentEvent)).one()
    assert event.day.isoformat() == days[-2] and event.subject.endswith("信号出现，2019 年以来 8 次命中 7 次")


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
    monkeypatch.setattr(update, "load_breadth_seed", lambda *_: None)
    monkeypatch.setattr(update, "load_chase_seed", lambda *_: None)
    monkeypatch.setattr(sources, "fetch_breadth", lambda *_: [])
    monkeypatch.setattr(sources, "fetch_moves", lambda *_: (0, {}))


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
    assert calls == ["000985", *sources.SECTORS, "932000"]
    calls.clear()
    update.refresh(db, date(2026, 1, 6))
    assert calls == ["000985"]


def test_trial_only_index_failing_is_not_a_failed_run(db, monkeypatch):
    """只有试用信号用到的指数取不到时，不触发重试，也不拖周六的周报。"""
    asked = []
    def index(http, code, start, end):
        asked.append(code)
        if code == "932000":
            raise RuntimeError
        return [(sources.INDEXES[code], date(2026, 1, 5), 1.0)]
    _fake_sources(monkeypatch, index)
    monkeypatch.setattr(sources, "fetch_etf_shares", lambda http, d: [("etf_510300", d, 1.0)])
    assert not update.refresh(db, date(2026, 1, 6)) and asked[-1] == "932000"
    asked.clear()
    assert not update.refresh(db, date(2026, 1, 6)) and asked == ["000985", "932000"]  # 下次照常再取
    assert sources.OPTIONAL <= set(sources.INDEXES) and list(sources.INDEXES)[-len(sources.OPTIONAL):] == list(sources.OPTIONAL)


def test_title_font_has_every_character_in_signal_names():
    ttLib = pytest.importorskip("fontTools.ttLib")
    pytest.importorskip("brotli")
    path = Path(__file__).resolve().parents[2] / "frontend/src/components/sentiment/display.woff2"
    have = set(ttLib.TTFont(path).getBestCmap())
    assert not {c for s in signals.SIGNALS for c in s["name"] if ord(c) not in have}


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


def test_temperature_is_the_average_of_what_the_page_shows():
    panel = signals.build_panel(make_points())
    T, shown = signals.temperature(panel), signals.snapshot(panel)
    parts = [r["percentile"] for r in shown["readings"]]
    assert abs(sum(parts) / 5 - T["score"].iloc[-1]) <= 0.5 and shown["temperature"]["score"] == int(T["score"].iloc[-1] + 1e-9)
    known = T.dropna()
    assert ((known >= 0) & (known <= 100)).all().all() and len(known) > 200
    bands = shown["temperature"]["bands"]
    assert [b["from"] for b in bands] == [0, 20, 40, 60, 80] and all(b["up_pct"] is None or 0 <= b["up_pct"] <= 100 for b in bands)


def test_etf_split_does_not_look_like_buying():
    days = pd.bdate_range("2022-08-22", periods=8)
    panel = pd.DataFrame({f"etf_{c}": 100.0 for c in signals.ETFS}, index=days)
    panel.loc[days >= signals.ETF_SPLIT[0], "etf_510500"] *= signals.ETF_SPLIT[1]
    total = signals.etf_total(panel)
    assert total.max() - total.min() < 1e-9


def test_temperature_only_uses_the_past():
    panel = signals.build_panel(make_points())
    cut = len(panel) - 40
    pd.testing.assert_frame_equal(signals.temperature(panel.iloc[:cut]), signals.temperature(panel).iloc[:cut])


def test_expensive_stocks_read_as_hot():
    panel = signals.build_panel(make_points())
    dear = panel.copy()
    dear.loc[dear.index[-30:], "pe_all"] = 500.0
    assert signals.temperature(dear)["erp"].iloc[-1] > 95


def test_temperature_is_withheld_when_a_gauge_is_missing():
    panel = signals.build_panel(make_points())
    panel["guarantee_ratio"] = float("nan")
    shown = signals.snapshot(panel)
    assert shown["temperature"]["score"] is None
    assert {r["id"]: r["percentile"] for r in shown["readings"]}["guarantee"] is None


@pytest.mark.parametrize("fragile, name", [(1, "脆弱"), (0.75, "脆弱"), (0.744, "偏弱"), (0.51, "偏弱"), (0.5, "偏强"), (0.26, "偏强"), (0.25, "强韧"), (0, "强韧")])
def test_strength_is_the_reverse_of_fragility(fragile, name):
    firm = signals.strength(pd.Series([fragile])).iloc[0]
    assert abs(firm - (100 - 100 * fragile)) <= 0.5 and signals.strength_name(firm) == name
