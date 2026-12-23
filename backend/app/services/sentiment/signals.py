"""信号与读数的纯计算。规则与参数在检验前冻结，修改任何参数都必须重新做样本外检验。

研究过程与完整结果见 docs/superpowers/specs/2026-12-22-ashare-sentiment-design.md。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.sentiment.sources import ETFS, SECTORS

SECTOR_NAMES = list(SECTORS.values())
FRAGILE_THRESHOLD = 0.75
COOLDOWN = 60
HORIZON = 60
OUT_OF_SAMPLE = pd.Timestamp("2019-01-01")
# 两融、龙虎榜、ETF 份额、中债收益率在次日才能稳定取到，进入面板时统一滞后一个交易日。
LAGGED = ["margin_bal", "lhb_amt", "cn2y", "margin_trade_share", "guarantee_ratio", "cn10y", *[f"etf_{c}" for c in ETFS]]


def build_panel(points: pd.DataFrame) -> pd.DataFrame:
    """points: 列 series/day/value。返回按交易日排列、已按公布时间滞后的面板。"""
    wide = points.pivot(index="day", columns="series", values="value")
    wide.index = pd.to_datetime(wide.index)
    wide = wide.sort_index()
    core = ["all", "sh", "hs300", "zz1000", "amt_all", "amt_hs300", "amt_zz1000", "amt_divlv", *SECTOR_NAMES]
    panel = wide[wide["all"].notna()].copy()
    # 末尾若有指数尚未更新齐，整天不参与计算，等下一次运行
    complete = panel[core].notna().all(axis=1)
    if not complete.any():
        raise ValueError("no complete trading day")
    panel = panel.loc[:complete[complete].index[-1]]
    for name in LAGGED:
        if name in panel:
            panel[name] = panel[name].shift(1)
        else:
            panel[name] = np.nan
    if "pe_all" not in panel:
        panel["pe_all"] = np.nan
    return panel


def fragility(P: pd.DataFrame) -> pd.DataFrame:
    """四项近三年分位数及等权均值 score（0–1，越高越脆弱）。"""
    Q = P[["all", "zz1000", "amt_zz1000", *SECTOR_NAMES]].ffill(limit=5)

    def ma(x):
        return x.rolling(120, min_periods=60).mean()

    ret = Q["all"].pct_change(fill_method=None)
    down = np.sqrt((ret.clip(upper=0) ** 2).rolling(60, min_periods=45).mean())
    gap = 1 - Q["all"] / ma(Q["all"])
    sectors, sector_ma = Q[SECTOR_NAMES], ma(Q[SECTOR_NAMES])
    breadth = (sectors < sector_ma).where(sector_ma.notna()).mean(axis=1)
    illiq = Q["zz1000"].pct_change(fill_method=None).abs() / Q["amt_zz1000"].where(Q["amt_zz1000"] > 0)
    illiq = illiq.rolling(20, min_periods=15).mean()
    illiq = illiq / illiq.rolling(250, min_periods=125).mean()
    X = pd.DataFrame({"downside": down.round(8), "trend": gap.round(8), "breadth": breadth.round(4), "illiquidity": illiq.round(6)})
    ranks = X.rolling(750, min_periods=250).rank(pct=True)
    ranks["score"] = ranks.mean(axis=1, skipna=False)
    return ranks


def margin_divergence(P: pd.DataFrame) -> pd.Series:
    """融资余额创一年新高，而上证指数低于一年高点至少 2%，且近 20 日未创一年新高。"""
    price, margin = P["sh"].ffill(limit=5), P["margin_bal"].ffill(limit=5)
    peak = price.rolling(250).max()
    recent_high = (price >= peak).rolling(20).max() > 0
    return ((margin >= margin.rolling(250).max()) & (price <= 0.98 * peak) & ~recent_high).fillna(False)


def lowvol_share_rank(P: pd.DataFrame) -> pd.Series:
    num, den = P["amt_divlv"].ffill(limit=5), P["amt_zz1000"].ffill(limit=5)
    share = num.rolling(20, min_periods=12).mean() / den.rolling(20, min_periods=12).mean()
    return share.rolling(250, min_periods=200).rank(pct=True)


def lowvol_neglect(P: pd.DataFrame) -> pd.Series:
    """红利低波成交额相对中证 1000 降至近一年最低 10%，且中证全指距 120 日高点不足 3%。"""
    rank, price = lowvol_share_rank(P), P["all"].ffill(limit=5)
    return ((rank < 0.10) & (price >= price.rolling(120).max() * 0.97)).fillna(False)


def small_cap_rank(P: pd.DataFrame) -> pd.Series:
    small, total = P["amt_zz1000"].ffill(limit=5), P["amt_all"].ffill(limit=5)
    share = small.rolling(20).mean() / total.rolling(20).mean()
    return (share / share.rolling(250).mean()).rolling(500, min_periods=250).rank(pct=True)


def small_cap_surge(P: pd.DataFrame) -> pd.Series:
    """中证 1000 成交占比相对自身一年均值的偏离，升至近两年最高 5%。"""
    return (small_cap_rank(P) >= 0.95).fillna(False)


def _rank_500(s: pd.Series) -> pd.Series:
    return s.rolling(500, min_periods=250).rank(pct=True)


def _mean_rank(parts: list[pd.Series]) -> pd.Series:
    return pd.concat([_rank_500(s.ffill(limit=5)) for s in parts], axis=1).mean(axis=1, skipna=False)


def heat_score(P: pd.DataFrame) -> pd.Series:
    Q = P[["all", "hs300", "zz1000", "amt_all", "amt_hs300", "amt_zz1000", "lhb_amt"]].ffill(limit=5)
    return _mean_rank([
        Q["lhb_amt"].rolling(20).sum() / Q["amt_all"].rolling(20).sum(),
        (Q["amt_zz1000"] / Q["amt_hs300"]).rolling(20).mean(),
        (Q["zz1000"] / Q["hs300"]).pct_change(60, fill_method=None),
        Q["all"].pct_change(fill_method=None).rolling(20).std(),
    ])


def speculative_heat(P: pd.DataFrame) -> pd.Series:
    """四项投机热度的近两年分位均值高于 65%，且两年期国债收益率低于 60 个交易日前。"""
    cn2y = P["cn2y"].ffill(limit=5)
    return (heat_score(P) > 0.65) & (cn2y < cn2y.shift(60))


def exhaustion_score(P: pd.DataFrame) -> pd.Series:
    Q = P[["all", "hs300", "zz1000", "amt_all", "lhb_amt"]].ffill(limit=5)
    close, amount = Q["all"], Q["amt_all"]
    up_amount = amount.where(close.pct_change(fill_method=None) > 0, 0)
    return _mean_rank([
        Q["lhb_amt"].rolling(20).sum() / amount.rolling(20).sum(),
        (Q["zz1000"] / Q["hs300"]).pct_change(60, fill_method=None),
        up_amount.rolling(20).sum() / amount.rolling(20).sum(),
        close.pct_change(20, fill_method=None) - close.pct_change(60, fill_method=None) / 3,
    ])


def speculative_exhaustion(P: pd.DataFrame) -> pd.Series:
    """龙虎榜占比、小盘相对涨幅、上涨日成交占比、涨跌加速度四项的近两年分位均值低于 30%。"""
    return exhaustion_score(P) < 0.30


def defensive_score(P: pd.DataFrame) -> pd.Series:
    L = np.log(P[["s_staple", "s_health", "all"]].ffill(limit=5))
    relative = (L["s_staple"] + L["s_health"]) / 2 - L["all"]
    windows = (40, 60, 90, 120)
    return sum(_rank_500(relative.diff(n)) for n in windows) / len(windows)


def defensive_abandoned(P: pd.DataFrame) -> pd.Series:
    """消费、医药在 40/60/90/120 日上相对全市场的强弱，近两年分位均值低于 25%。"""
    return defensive_score(P) < 0.25


def onsets(active: pd.Series) -> list[int]:
    result, last = [], -(10**9)
    for i in np.flatnonzero(active.to_numpy()):
        if i - last >= COOLDOWN:
            result.append(int(i))
            last = i
    return result


def forward_outcomes(price: pd.Series) -> pd.DataFrame:
    """信号日 T 收盘后得知，从 T+1 收盘起算未来 60 个交易日的收益与最大跌幅。"""
    p = price.to_numpy(float)
    n = len(p)
    ret, low = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n - HORIZON - 1):
        window = p[i + 2:i + HORIZON + 2] / p[i + 1] - 1
        ret[i], low[i] = window[-1], window.min()
    return pd.DataFrame({"ret": ret, "low": low}, index=price.index)


# name、plain 和 outcome 写给第一次来的人看，网页和邮件共用；rule 是准确规则。
SIGNALS = [
    {"id": "speculative_heat", "name": "炒作过热", "price": "all", "hit": "ret", "level": 0.0,
     "needs": ("lhb_amt", "cn2y"), "outcome": "跌了", "hindsight": False,
     "plain": "把短线资金、小公司股票的成交和涨势、大盘的波动放在一起看，比过去两年的多数时候都热。同时，两年期国债利率比三个月前低。",
     "rule": "龙虎榜成交占比、小盘成交热度、小盘相对涨幅和市场波动四项的近两年分位数均值高于 65，同时两年期国债收益率低于 60 个交易日前。"},
    {"id": "defensive_abandoned", "name": "消费和医药掉队", "price": "all", "hit": "up", "level": 0.0,
     "needs": ("s_staple", "s_health"), "outcome": "涨了", "hindsight": False,
     "plain": "食品饮料和医药，是行情不好时大家爱躲进去的股票。和大盘比，它们最近的表现比过去两年的多数时候都弱，通常表示大家没有急着避险。",
     "rule": "消费和医药相对全市场的强弱（40 到 120 日四个窗口），近两年分位数均值低于 25。"},
    {"id": "speculative_exhaustion", "name": "炒作退潮", "price": "all", "hit": "up", "level": 0.0,
     "needs": ("lhb_amt",), "outcome": "涨了", "hindsight": False,
     "plain": "把热门股的抢购、小公司股票的涨势、上涨时的成交放在一起看，比过去两年的多数时候都冷。",
     "rule": "龙虎榜成交占比、小盘相对涨幅、上涨日成交占比和涨跌加速度四项的近两年分位数均值低于 30。"},
    {"id": "lowvol_neglect", "name": "稳健股被冷落", "price": "all", "hit": "ret", "level": 0.0, "needs": ("amt_divlv",),
     "outcome": "跌了", "hindsight": False,
     "plain": "大盘接近半年来的高点，钱更多地涌向小公司。相比之下，分红稳定、波动小的股票少有人关心。",
     "rule": "中证全指距 120 日高点不足 3%，同时红利低波的成交额相对中证 1000 降到近一年最低的 10%。"},
    {"id": "margin_divergence", "name": "借钱炒股创新高，大盘没跟上", "price": "sh", "hit": "ret", "level": 0.0, "needs": ("margin_bal",),
     "outcome": "跌了", "hindsight": True,
     "plain": "借来买股票的钱到了一年来最多，上证指数却还没回到之前的高点。",
     "rule": "融资余额创一年新高，上证指数比一年高点低 2% 以上，且近 20 个交易日没有创新高。"},
    {"id": "small_cap_surge", "name": "成交涌向小公司", "price": "all", "hit": "ret", "level": 0.0, "needs": ("amt_zz1000",),
     "outcome": "跌了", "hindsight": False,
     "plain": "小公司股票占全市场成交的比重，比过去一年的平常水平高，高出的幅度近两年少见。这里只看成交，不看涨跌。",
     "rule": "中证 1000 的成交占比偏离自身一年均值的程度，达到近两年最高的 5%。"},
    {"id": "fragility", "name": "市场很脆弱", "price": "all", "hit": "low", "level": -0.08, "needs": ("all",),
     "outcome": "期间跌超过 8%", "hindsight": False,
     "plain": "跌得急、跌得广，小公司股票也不好卖，几件事凑到了一起。",
     "rule": "下行波动、跌破 120 日均线的幅度、行业普跌程度、小盘流动性四项的近三年分位数均值达到 75。"},
]

# 强度分：50 = 与基准相当。先假想有 20 次与基准相同的触发，再并入实际结果，次数越少越靠近 50。
PRIOR = 20
MAIL_SCORE = 60


def strength(hits: int, n: int, base: float) -> int:
    shrunk = (hits + PRIOR * base) / (n + PRIOR)
    return round(min(100.0, max(0.0, 50 + 250 * (shrunk - base))))


def _hits(outcome: pd.Series, kind: str, level: float) -> pd.Series:
    if kind == "up":
        return outcome > level
    return (outcome <= level) if level < 0 else (outcome < level)


def evaluate(P: pd.DataFrame) -> list[dict]:
    score = fragility(P)["score"]
    active_by_id = {"fragility": score >= FRAGILE_THRESHOLD, "margin_divergence": margin_divergence(P),
                    "lowvol_neglect": lowvol_neglect(P), "small_cap_surge": small_cap_surge(P),
                    "speculative_heat": speculative_heat(P), "speculative_exhaustion": speculative_exhaustion(P),
                    "defensive_abandoned": defensive_abandoned(P)}
    recent = P.index >= OUT_OF_SAMPLE
    result = []
    for spec in SIGNALS:
        active = active_by_id[spec["id"]]
        outcome = forward_outcomes(P[spec["price"]])["low" if spec["hit"] == "low" else "ret"]
        known = outcome.notna()
        hits = _hits(outcome, spec["hit"], spec["level"])
        # 最新输入缺失时不能说“未触发”，也不能把由旧值推算的当天算作触发
        current = bool(active.iloc[-1]) if P[list(spec["needs"])].iloc[-1].notna().all() else None
        fired = [i for i in onsets(active) if current is not None or i != len(P) - 1]
        firings = [{"day": P.index[i].date().isoformat(), "end": P.index[min(i + HORIZON + 1, len(P) - 1)].date().isoformat(),
                    "outcome": round(100 * float(outcome.iloc[i]), 1) if known.iloc[i] else None,
                    "hit": bool(hits.iloc[i]) if known.iloc[i] else None} for i in fired]
        settled = [f for f in firings if f["hit"] is not None and f["day"] >= OUT_OF_SAMPLE.date().isoformat()]
        base = float(hits[known & recent].mean()) if (known & recent).any() else None
        n, n_hits = len(settled), sum(f["hit"] for f in settled)
        points = None if base is None else strength(n_hits, n, base)
        entry = {**{k: spec[k] for k in ("id", "name", "plain", "rule", "outcome", "hindsight")},
                 "index": spec["price"],
                 "leans": "up" if spec["hit"] == "up" else "down",
                 "active": current,
                 "score": points, # 脆弱度看的是期间最大跌幅，和其他信号的涨跌不是一回事，只作为现状展示
                 "mails": spec["hit"] != "low" and points is not None and points >= MAIL_SCORE, "firings": firings,
                 "record": {"n": n, "hits": n_hits, "base_pct": None if base is None else round(100 * base)}}
        if spec["id"] == "fragility" and (active & known & recent).any():
            entry["state_record"] = {"active_pct": round(100 * float(hits[active & known & recent].mean())),
                                     "base_pct": round(100 * base)}
        result.append(entry)
    return sorted(result, key=lambda e: -(e["score"] or 0))


def _pct_rank(s: pd.Series, window: int = 750) -> pd.Series:
    return s.rolling(window, min_periods=250).rank(pct=True)


def readings(P: pd.DataFrame) -> list[dict]:
    """描述性温度计：近三年分位数。没有经过预测力检验，不触发提醒。"""
    ma20 = lambda s: s.rolling(20, min_periods=12).mean()  # noqa: E731
    specs = [
        ("turnover", "市场成交额", "中证全指 20 日均值，亿元", ma20(P["amt_all"]), 0),
        ("small_share", "小盘成交占比", "中证 1000 / 全市场，%", 100 * ma20(P["amt_zz1000"]) / ma20(P["amt_all"]), 1),
        ("margin_share", "融资交易占比", "占市场成交额，%", P["margin_trade_share"], 1),
        ("guarantee", "两融平均担保比例", "越低越接近平仓线，%", P["guarantee_ratio"], 0),
        ("erp", "股债利差", "盈利收益率减 10 年国债，%", 100 / P["pe_all"] - P["cn10y"], 2),
    ]
    out = []
    for key, name, unit, series, digits in specs:
        clean = series.dropna()
        if len(clean) < 250 or (P.index[-1] - clean.index[-1]).days > 15:
            out.append({"id": key, "name": name, "unit": unit, "value": None, "percentile": None})
            continue
        out.append({"id": key, "name": name, "unit": unit, "value": round(float(clean.iloc[-1]), digits),
                    "percentile": round(100 * float(_pct_rank(clean).iloc[-1]))})
    return out


def _column(series: pd.Series, digits: int) -> list[float | None]:
    return [None if pd.isna(v) else round(float(v), digits) for v in series]


def snapshot(P: pd.DataFrame) -> dict:
    parts = fragility(P)
    last = parts.iloc[-1]
    view = P[P.index >= OUT_OF_SAMPLE]
    # 面板里的次日数据滞后了一天，展示时放回它自己的日期
    shown = P[["margin_bal", *[f"etf_{c}" for c in ETFS]]].shift(-1)[P.index >= OUT_OF_SAMPLE]
    etf = shown[[f"etf_{c}" for c in ETFS]].sum(axis=1, min_count=len(ETFS))
    return {
        "as_of": P.index[-1].date().isoformat(),
        "fragility": {"score": None if pd.isna(last["score"]) else int(100 * float(last["score"]) + 1e-9),  # 向下取整，避免 74.6 显示成 75
                      "threshold": round(100 * FRAGILE_THRESHOLD),
                      "parts": [{"id": k, "name": n, "percentile": None if pd.isna(last[k]) else round(100 * float(last[k]))}
                                for k, n in (("downside", "下行波动"), ("trend", "跌破 120 日均线幅度"),
                                             ("breadth", "行业普跌程度"), ("illiquidity", "小盘流动性紧张"))]},
        "signals": evaluate(P),
        "mail_score": MAIL_SCORE,
        "readings": readings(P),
        "history": {"day": [d.date().isoformat() for d in view.index], "sh": _column(view["sh"], 1), "all": _column(view["all"], 1),
                    "margin": _column(shown["margin_bal"], 0), "etf": _column(etf, 1),
                    "fragility": _column(np.floor(100 * parts.loc[view.index, "score"] + 1e-9), 0)},
    }
