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
# 两融、ETF 份额、中债收益率均在次日才可得，进入面板时统一滞后一个交易日。
LAGGED = ["margin_bal", "margin_trade_share", "guarantee_ratio", "cn10y", *[f"etf_{c}" for c in ETFS]]


def build_panel(points: pd.DataFrame) -> pd.DataFrame:
    """points: 列 series/day/value。返回按交易日排列、已按公布时间滞后的面板。"""
    wide = points.pivot(index="day", columns="series", values="value")
    wide.index = pd.to_datetime(wide.index)
    wide = wide.sort_index()
    core = ["all", "sh", "zz1000", "amt_all", "amt_zz1000", *SECTOR_NAMES]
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
    price, margin = P["sh"], P["margin_bal"]
    peak = price.rolling(250).max()
    recent_high = (price >= peak).rolling(20).max() > 0
    return ((margin >= margin.rolling(250).max()) & (price <= 0.98 * peak) & ~recent_high).fillna(False)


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


SIGNALS = [
    {"id": "fragility", "tier": "validated", "name": "市场脆弱度进入高位", "price": "all", "hit": "low", "level": -0.08,
     "outcome": "随后 60 个交易日内最大跌幅超过 8%",
     "summary": "下行波动、跌破 120 日均线的幅度、行业普跌程度、小盘股流动性四项合成，近三年分位数均值达到 75。"},
    {"id": "margin_divergence", "tier": "watch", "name": "两融与指数背离", "price": "sh", "hit": "ret", "level": 0.0,
     "outcome": "60 个交易日后上证指数低于信号后首日收盘",
     "summary": "融资余额创一年新高，上证指数却比一年高点低 2% 以上，且近 20 个交易日没有再创新高。"},
]


def _hits(outcome: pd.Series, level: float) -> pd.Series:
    return (outcome <= level) if level < 0 else (outcome < level)


def evaluate(P: pd.DataFrame) -> list[dict]:
    active_by_id = {"fragility": fragility(P)["score"] >= FRAGILE_THRESHOLD, "margin_divergence": margin_divergence(P)}
    result = []
    for spec in SIGNALS:
        active = active_by_id[spec["id"]]
        outcome = forward_outcomes(P[spec["price"]])[spec["hit"]]
        known = outcome.notna()
        hits = _hits(outcome, spec["level"])
        first = active.to_numpy().argmax() if active.any() else 0
        base_mask = known & (np.arange(len(P)) >= first)
        firings = [{"day": P.index[i].date().isoformat(),
                    "outcome": round(100 * float(outcome.iloc[i]), 1) if known.iloc[i] else None,
                    "hit": bool(hits.iloc[i]) if known.iloc[i] else None} for i in onsets(active)]
        settled = [f for f in firings if f["hit"] is not None]
        recent = known & (P.index >= OUT_OF_SAMPLE)
        entry = {**{k: spec[k] for k in ("id", "tier", "name", "summary", "outcome")},
                 "active": bool(active.iloc[-1]), "firings": firings,
                 "record": {"n": len(settled), "hits": sum(f["hit"] for f in settled),
                            "base_pct": round(100 * float(hits[base_mask].mean())) if base_mask.any() else None}}
        if spec["tier"] == "validated" and (active & recent).any():
            entry["state_record"] = {"since": "2019", "active_pct": round(100 * float(hits[active & recent].mean())),
                                     "base_pct": round(100 * float(hits[recent].mean()))}
        result.append(entry)
    return result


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
    etf = view[[f"etf_{c}" for c in ETFS]].sum(axis=1, min_count=len(ETFS))
    return {
        "as_of": P.index[-1].date().isoformat(),
        "fragility": {"score": None if pd.isna(last["score"]) else round(100 * float(last["score"])),
                      "threshold": round(100 * FRAGILE_THRESHOLD),
                      "parts": [{"id": k, "name": n, "percentile": None if pd.isna(last[k]) else round(100 * float(last[k]))}
                                for k, n in (("downside", "下行波动"), ("trend", "跌破 120 日均线幅度"),
                                             ("breadth", "行业普跌程度"), ("illiquidity", "小盘流动性紧张"))]},
        "signals": evaluate(P),
        "readings": readings(P),
        "history": {"day": [d.date().isoformat() for d in view.index], "sh": _column(view["sh"], 1),
                    "margin": _column(view["margin_bal"], 0), "etf": _column(etf, 1),
                    "fragility": _column(100 * parts.loc[view.index, "score"], 0)},
    }
