"""每种苗头离出现还有多远。只作描述：离得近不代表会出现，也没有检验过预测力。

规则本身在 signals.py；这里只量每个条件还差多少，两边是否一致由测试保证。
"""
from __future__ import annotations

import pandas as pd

from app.services.sentiment import signals


def gaps(P: pd.DataFrame) -> dict[str, list[pd.Series]]:
    """每个条件还差多少，不大于 0 表示已满足。"""
    sh, margin, close = P["sh"].ffill(limit=5), P["margin_bal"].ffill(limit=5), P["all"].ffill(limit=5)
    peak, cn2y = sh.rolling(250).max(), P["cn2y"].ffill(limit=5)
    return {
        "margin_divergence": [1 - margin / margin.rolling(250).max(), sh / peak - 0.98, (sh >= peak).rolling(20).max()],
        "lowvol_neglect": [signals.lowvol_share_rank(P) - 0.10, 0.97 - close / close.rolling(120).max()],
        "small_cap_surge": [0.95 - signals.small_cap_rank(P)],
        "speculative_heat": [0.65 - signals.heat_score(P), cn2y - cn2y.shift(60)],
        "speculative_exhaustion": [signals.exhaustion_score(P) - 0.30],
        "defensive_abandoned": [signals.defensive_score(P) - 0.25],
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
