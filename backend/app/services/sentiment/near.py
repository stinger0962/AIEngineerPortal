"""每种信号离出现还有多远。只作描述：离得近不代表会出现，也没有检验过预测力。

规则本身在 signals.py；这里只量每个条件还差多少，两边是否一致由测试保证。
"""
from __future__ import annotations

import pandas as pd

from app.services.sentiment import signals


def gaps(P: pd.DataFrame) -> dict[str, list[pd.Series]]:
    """单独发邮件的几种，每个条件还差多少；小于 0（组合信号是不大于 0）表示已满足。"""
    close, cn2y = P["all"].ffill(limit=5), P["cn2y"].ffill(limit=5)
    return {
        "lowvol_neglect": [signals.lowvol_share_rank(P) - 0.10, 0.97 - close / close.rolling(120).max()],
        "top_combo": [signals.TOGETHER - signals.lit_count(signals.lanes(P)).astype(float)],
        "speculative_heat": [0.65 - signals.heat_score(P), cn2y - cn2y.shift(60)],
        "panic_shock": [1.7 - signals.shock_ratio(P)],
        "falling_together": [0.8 - signals.alike_rank(P), close / close.rolling(250, min_periods=200).max() - 0.9],
    }


def nearness(P: pd.DataFrame) -> dict[str, int | None]:
    """2019 年以来，有百分之几的日子离得比现在远。"""
    recent = P.index >= signals.OUT_OF_SAMPLE
    out: dict[str, int | None] = {}
    for key, parts in gaps(P).items():
        short = [g[recent].clip(lower=0) for g in parts]
        total = sum(g / (g.std() or 1) for g in short)
        known = total.dropna()
        out[key] = round(100 * float((known > known.iloc[-1]).mean())) if len(known) and known.index[-1] == P.index[-1] else None
    return out
