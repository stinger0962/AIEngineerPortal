"""信号与读数的纯计算。规则与参数在检验前冻结，修改任何参数都必须重新做样本外检验。

研究过程与完整结果见 docs/superpowers/specs/2026-12-22-ashare-sentiment-design.md。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.sentiment.sources import ETFS, SECTORS

SECTOR_NAMES = list(SECTORS.values())
FRAGILE_THRESHOLD = 0.75
FRAGILE_FALL = -0.08
COOLDOWN = 60
HORIZON = 60
OUT_OF_SAMPLE = pd.Timestamp("2019-01-01")
EARLIER = pd.Timestamp("2006-02-01")  # 更早的数据不够算一年高点
BIG = 10.0  # 三个月内从高点回撤（或从低点反弹）满 10% 才算一次大的
LIT = 20  # 一种信号出现后，在时间轴上算亮 20 个交易日
TOGETHER = 3  # 同时亮着这么多种见顶信号，算一次组合信号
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
    """融资余额创一年新高，而上证指数低于一年高点 5% 以上。"""
    price, margin = P["sh"], P["margin_bal"].ffill(limit=5)
    return ((price < 0.95 * price.rolling(250, min_periods=200).max())
            & (margin >= 0.9999 * margin.rolling(250, min_periods=200).max())).fillna(False)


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


def small_vs_bond(P: pd.DataFrame) -> pd.Series:
    """60 日内中证 1000 跑赢沪深 300 的幅度进入近两年前 25%，同时十年期国债收益率低于 60 个交易日前。"""
    Q = P[["zz1000", "hs300", "cn10y"]].ffill(limit=5)
    lead = np.log(Q["zz1000"] / Q["hs300"]).diff(60)
    return (_rank_500(lead) > 0.75) & (Q["cn10y"].diff(60) < 0)


def froth_crack(P: pd.DataFrame) -> pd.Series:
    """小盘、信息技术、龙虎榜三项热度的近两年分位均值高于 70%，而中证全指已跌破 30 日均线。"""
    Q = P[["all", "hs300", "zz1000", "s_it", "amt_all", "lhb_amt"]].ffill(limit=5)
    close = Q["all"]
    parts = [(Q["zz1000"] / Q["hs300"]).pct_change(60, fill_method=None), (Q["s_it"] / close).pct_change(60, fill_method=None),
             Q["lhb_amt"].rolling(20).sum() / Q["amt_all"].rolling(20).sum()]
    return (sum(_rank_500(x) for x in parts) / 3 > 0.70) & (close < close.rolling(30).mean())


def _surprise(y: pd.Series, x: pd.Series) -> pd.Series:
    """y 比按近两年关系由 x 推算的水平高出多少个标准差。"""
    beta = y.rolling(500, min_periods=250).cov(x) / x.rolling(500, min_periods=250).var()
    gap = y - beta * x
    window = gap.rolling(500, min_periods=250)
    return (gap - window.mean()) / window.std()


def narrow_churn(P: pd.DataFrame) -> pd.Series:
    """近 40 日内大盘在高位而多数行业离高点异常远；如今成交额增幅远超涨幅应有的水平，大盘离一年高点仍不足 10%。"""
    Q = P[["all", "amt_all", *SECTOR_NAMES]].ffill(limit=5)

    def height(x):
        return x / x.rolling(250, min_periods=200).max()

    top = height(Q["all"])
    gap = np.log(top) - np.log(height(Q[SECTOR_NAMES])).mean(axis=1)
    narrow = (top > 0.95) & (_rank_500(gap) > 0.7)
    churn = _surprise(np.log(Q["amt_all"].rolling(20).mean()).diff(20), np.log(Q["all"]).diff(20))
    return (narrow.astype(float).rolling(40, min_periods=1).max() > 0) & (churn > 1) & (top > 0.9)


def shock_ratio(P: pd.DataFrame) -> pd.Series:
    fall = np.log(P["all"]).diff().clip(upper=0) ** 2

    def size(n):
        return np.sqrt(fall.rolling(n).mean())

    return (size(10) + size(15) + size(20)) / 3 / size(250)


def panic_shock(P: pd.DataFrame) -> pd.Series:
    """近 10、15、20 日下行波动的平均，超过近一年下行波动的 1.7 倍。"""
    return shock_ratio(P) > 1.7


def margin_absorbed(P: pd.DataFrame) -> pd.Series:
    """中证全指较 120 日高点（对数）低 10% 以上，近 5 日上涨，而融资余额近 5 日减少 2% 以上。"""
    Q = np.log(P[["all", "margin_bal"]].ffill(limit=5))
    close, margin = Q["all"], Q["margin_bal"]
    return (close - close.rolling(120, min_periods=80).max() < -0.10) & (close.diff(5) > 0) & (margin.diff(5) < -0.02)


def refuge_sold(P: pd.DataFrame) -> pd.Series:
    """中证全指较一年高点低 15% 以上、20 日内再跌 5% 以上，而消费、医药、公用事业跌得比按以往关系推算的多 1.5 个标准差。"""
    Q = P[["all", "s_staple", "s_health", "s_util"]].ffill(limit=5)
    close = np.log(Q["all"])
    shelter = np.log(Q[["s_staple", "s_health", "s_util"]]).mean(axis=1) - close
    return ((Q["all"] < 0.85 * Q["all"].rolling(250, min_periods=200).max()) & (close.diff(20) < -0.05)
            & (_surprise(shelter.diff(20), close.diff(20)) < -1.5))


def falling_together(P: pd.DataFrame) -> pd.Series:
    """中证全指较一年高点低 10% 以上，且十个行业与它的 20 日平均相关系数处于近两年最高的 20%。"""
    Q = P[["all", *SECTOR_NAMES]].ffill(limit=5)
    move = np.log(Q).diff()
    alike = move[SECTOR_NAMES].rolling(20).corr(move["all"]).mean(axis=1)
    return (_rank_500(alike) > 0.8) & (Q["all"] <= 0.9 * Q["all"].rolling(250, min_periods=200).max())


def lately(active: pd.Series) -> pd.Series:
    """最近 LIT 个交易日内出现过，时间轴上就算亮着。"""
    return active.astype(float).rolling(LIT, min_periods=1).max() > 0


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


def paths(price: pd.Series, leans: str) -> pd.DataFrame:
    """从 T+1 收盘起的三个月里，走反多少（early）、第几天到顶或底（turn_day）、随后最大的一次回撤或反弹（swing）、
    这次波动结束时比起点多走了多少（net，正数表示朝信号的方向），
    以及整个三个月里走反最多的时候（against）。单位均为 %。"""
    p = np.log(price.to_numpy(float))
    n, down = len(p), leans == "down"
    out = np.full((n, 5), np.nan)
    for i in range(n - HORIZON - 1):
        w = (p[i + 1:i + HORIZON + 2] - p[i + 1]) * (1 if down else -1)
        drop = np.maximum.accumulate(w) - w
        end = int(np.argmax(drop))
        turn = int(np.argmax(w[:end + 1]))
        fall, rise = lambda x: 100 * (1 - np.exp(-x)), lambda x: 100 * (np.exp(x) - 1)
        against, along = (rise, fall) if down else (fall, rise)
        out[i] = against(w[turn]), turn, along(drop[end]), along(-w[end]), against(w.max())
    return pd.DataFrame(out, columns=["early", "turn_day", "swing", "net", "against"], index=price.index)


# name 和 plain 写给第一次来的人看，网页和邮件共用；rule 是准确规则。mails：出现时单独发邮件，其余写进每周小结。
SIGNALS = [
    {"id": "lowvol_neglect", "name": "高位撤离稳健股", "leans": "down", "kind": "main", "mails": True, "needs": ("amt_divlv",),
     "plain": "大盘接近半年来的高点，钱却从分红稳定、波动小的股票里撤走，涌向小公司。单看哪一样都不太说明问题，两样凑在一起才准。",
     "rule": "中证全指距 120 日高点不足 3%，同时红利低波的成交额相对中证 1000 降到近一年最低的 10%。"},
    {"id": "top_combo", "name": "几种见顶信号一起亮", "leans": "down", "kind": "combo", "mails": True, "needs": (),
     "plain": "每种见顶信号出现以后，我们算它亮一个月。这里看的是，有没有三种或更多同时亮着。",
     "rule": "每种见顶信号出现后算亮 20 个交易日，同一天亮着的达到 3 种。"},
    {"id": "narrow_churn", "name": "少数行业硬撑，成交偏大", "leans": "down", "kind": "lane", "mails": False, "needs": ("amt_all",),
     "plain": "大盘还在高位附近，其实只靠少数行业撑着，多数行业早就离高点很远。这时的成交，也比大盘这样的涨跌通常会有的多。",
     "rule": "近 40 日内，中证全指距一年高点不足 5%，且它与十个行业平均高度之差处于近两年最高的 30%；如今 20 日成交额增幅比按涨幅推算的高 1 个标准差以上，且距一年高点仍不足 10%。"},
    {"id": "small_vs_bond", "name": "小公司走强，债市却在担心", "leans": "down", "kind": "lane", "mails": False, "needs": ("cn10y",),
     "plain": "这三个月，小公司股票和大公司相比，表现在近两年里算强的，十年期国债利率却在往下走。买小公司的人在赌以后更好，买国债的人却在担心经济。",
     "rule": "中证 1000 相对沪深 300 的 60 日涨幅处于近两年最高的 25%，同时十年期国债收益率低于 60 个交易日前。"},
    {"id": "speculative_heat", "name": "炒作过热，利率却在降", "leans": "down", "kind": "lane", "mails": False, "needs": ("lhb_amt", "cn2y"),
     "plain": "把短线资金、小公司股票的成交和涨势、大盘的波动放在一起看，比过去两年的多数时候都热。同时，两年期国债利率比三个月前低。",
     "rule": "龙虎榜成交占比、小盘成交热度、小盘相对涨幅和市场波动四项的近两年分位数均值高于 65，同时两年期国债收益率低于 60 个交易日前。"},
    {"id": "froth_crack", "name": "炒得还热，大盘先松了", "leans": "down", "kind": "lane", "mails": False, "needs": ("lhb_amt",),
     "plain": "把小公司、科技股和短线资金合在一起看，还很热，大盘却已经跌到最近一个半月的平均价下面。",
     "rule": "中证 1000 相对沪深 300 的 60 日涨幅、信息技术相对全市场的 60 日涨幅、龙虎榜成交占比三项的近两年分位数均值高于 70，同时中证全指低于 30 日均线。"},
    {"id": "small_cap_surge", "name": "成交涌向小公司", "leans": "down", "kind": "lane", "mails": False, "needs": ("amt_zz1000",),
     "plain": "小公司股票占全市场成交的比重，比过去一年的平常水平高，高出的幅度近两年少见。这里只看成交，不看涨跌。",
     "rule": "中证 1000 的成交占比偏离自身一年均值的程度，达到近两年最高的 5%。"},
    {"id": "margin_divergence", "name": "借钱炒股创新高，大盘差一截", "leans": "down", "kind": "lane", "mails": False, "needs": ("margin_bal",),
     "plain": "借来买股票的钱到了一年来最多，上证指数却比一年来的高点低 5% 以上。",
     "rule": "融资余额创一年新高，同时上证指数比一年高点低 5% 以上。"},
    {"id": "panic_shock", "name": "突然恐慌", "leans": "up", "kind": "main", "mails": True, "needs": ("all",),
     "plain": "最近两三周跌的那些天，跌得比过去一年里的平常情况猛得多。",
     "rule": "近 10、15、20 日下行波动的平均，超过近一年下行波动的 1.7 倍。"},
    {"id": "margin_absorbed", "name": "借钱的在减仓，大盘却涨了", "leans": "up", "kind": "lane", "mails": False, "needs": ("margin_bal",),
     "plain": "大盘已经跌了不少。这一周，借钱炒股的人还在明显减仓，大盘却不跌反涨。",
     "rule": "中证全指比 120 日高点低约 10% 以上，近 5 日上涨，而融资余额近 5 日减少约 2% 以上。"},
    {"id": "refuge_sold", "name": "避风港也被抛售", "leans": "up", "kind": "lane", "mails": False, "needs": ("s_staple", "s_health", "s_util"),
     "plain": "大盘跌了很多，还在继续跌。平时更抗跌的食品、医药、水电这些股票，这次跌得比以往这种时候更多。",
     "rule": "中证全指比一年高点低 15% 以上，且 20 日内又跌约 5% 以上；同时消费、医药、公用事业相对全市场的表现，比按近两年关系推算的低 1.5 个标准差以上。"},
    {"id": "falling_together", "name": "跌深了，好坏一起跌", "leans": "up", "kind": "lane", "mails": False, "needs": ("all",),
     "plain": "大盘比一年来的高点低 10% 以上，而且各行各业几乎同涨同跌，步调比近两年的多数时候都一致。亮了不等于已经到底，过去常常先再跌一段，才有大反弹。",
     "rule": "十个行业与中证全指的 20 日相关系数取平均，处于近两年最高的 20%，同时中证全指比一年高点低 10% 以上。"},
]
SPECS = {s["id"]: s for s in SIGNALS}


def lanes(P: pd.DataFrame) -> dict[str, pd.Series]:
    rules = {"lowvol_neglect": lowvol_neglect, "narrow_churn": narrow_churn, "small_vs_bond": small_vs_bond, "speculative_heat": speculative_heat,
             "froth_crack": froth_crack, "small_cap_surge": small_cap_surge, "margin_divergence": margin_divergence,
             "panic_shock": panic_shock, "margin_absorbed": margin_absorbed, "refuge_sold": refuge_sold, "falling_together": falling_together}
    # 末尾几天数据还没到的，不拿旧值推算，一律当作没亮；中间偶尔缺一两天不受影响
    return {key: rule(P).fillna(False).astype(bool) & P[list(SPECS[key]["needs"])].bfill().notna().all(axis=1) for key, rule in rules.items()}


def lit_count(active: dict[str, pd.Series]) -> pd.Series:
    """同一天亮着几种见顶信号。"""
    return sum(lately(a).astype(int) for key, a in active.items() if SPECS[key]["leans"] == "down")


def top_combo(P: pd.DataFrame) -> pd.Series:
    return lit_count(lanes(P)) >= TOGETHER


def _known_now(P: pd.DataFrame, needs: tuple[str, ...]) -> bool:
    return bool(P[list(needs)].iloc[-1].notna().all())


def _rate(hit: pd.Series, where: pd.Series) -> tuple[int, int | None]:
    n = int(where.sum())
    return n, round(100 * float(hit[where].mean())) if n else None


def alike_rate(price: pd.Series, hit: pd.Series, where: pd.Series) -> pd.Series:
    """基准：在 where 这些日子里，近 60 日涨跌幅度和当天最接近的一成（分位相差不到 5 个百分点），应验的比例。
    波动大的时候本来就更容易碰到 10%，只跟同样动荡的日子比，才看得出信号本身有没有用。"""
    shaky = np.log(price).diff().rolling(HORIZON, min_periods=40).std()
    rank = shaky[price.index >= EARLIER].rank(pct=True).reindex(price.index)
    days = where & rank.notna()
    order = rank[days].sort_values()
    total = np.concatenate([[0], hit[order.index].astype(float).cumsum()])
    lo, hi = np.searchsorted(order, rank - 0.05), np.searchsorted(order, rank + 0.05, side="right")
    count = hi - lo
    return pd.Series((total[hi] - total[lo]) / np.where(count, count, np.nan), index=price.index).where(rank.notna())


def settle(row: pd.Series) -> dict:
    """一次信号满三个月后的结果；还没满时都是 None。"""
    if pd.isna(row["swing"]):
        return {"swing": None, "early": None, "net": None, "turn_day": None, "hit": None}
    return {"swing": round(float(row["swing"]), 1), "early": round(float(row["early"]), 1), "net": round(float(row["net"]), 1),
            "turn_day": int(row["turn_day"]), "hit": bool(row["swing"] >= BIG)}


def evaluate(P: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """返回全部信号，以及“同时亮几种见顶信号”对应的回撤比例。"""
    active = lanes(P)
    count = lit_count(active)
    now = {key: _known_now(P, SPECS[key]["needs"]) for key in active}
    down_known = all(now[key] for key in active if SPECS[key]["leans"] == "down")
    # 有的数据没到时，凑不够三种不能说没有；已经凑够了就是真的
    now["top_combo"] = down_known or bool(count.iloc[-1] >= TOGETHER)
    active["top_combo"] = count >= TOGETHER
    outcome = {leans: paths(P["all"], leans) for leans in ("down", "up")}
    periods = {"record": P.index >= OUT_OF_SAMPLE, "earlier": (P.index >= EARLIER) & (P.index < OUT_OF_SAMPLE)}
    view = P.index[P.index >= OUT_OF_SAMPLE]
    usual = {(leans, name): alike_rate(P["all"], out["swing"] >= BIG, out["swing"].notna() & period)
             for leans, out in outcome.items() for name, period in periods.items()}
    result = []
    for spec in SIGNALS:
        key, out = spec["id"], outcome[spec["leans"]]
        fired = [i for i in onsets(active[key]) if P.index[i] >= EARLIER]
        firings = [{"day": P.index[i].date().isoformat(), "end": P.index[min(i + HORIZON + 1, len(P) - 1)].date().isoformat(),
                    **settle(out.iloc[i])} for i in fired]
        entry = {**{k: spec[k] for k in ("id", "name", "plain", "rule", "leans", "kind", "mails")},
                 "active": bool(active[key].iloc[-1]) if now[key] else None, "firings": firings}
        for name, period in periods.items():
            settled = [i for i, f in zip(fired, firings) if period[i] and f["hit"] is not None]
            base = usual[spec["leans"], name].iloc[settled].mean()
            entry[name] = {"n": len(settled), "hits": int((out["swing"].iloc[settled] >= BIG).sum()), "base_pct": None if pd.isna(base) else round(100 * float(base))}
        good = [f for f in firings if f["hit"]]
        entry["temper"] = {"hits": len(good), "early5": sum(f["early"] >= 5 for f in good), "early": round(float(np.median([f["early"] for f in good])), 1),
                           "turn_day": round(float(np.median([f["turn_day"] for f in good]))), "worst": round(float(out["against"].iloc[fired].max()), 1)} if good else None
        shown = active[key] if spec["kind"] == "combo" else lately(active[key])
        entry["lit"] = _spans(shown[view])
        result.append(entry)
    down = outcome["down"]["swing"]
    table = []
    for k in range(TOGETHER + 1):
        same = (count >= k) if k == TOGETHER else (count == k)
        row = {"count": k, "more": k == TOGETHER}
        for name, period in periods.items():
            days = same & down.notna() & period
            n, pct = _rate(down >= BIG, days)
            base = usual["down", name][days].mean()
            row[name] = {"days": n, "pct": pct, "base_pct": None if pd.isna(base) else round(100 * float(base))}
        table.append(row)
    return result, table


def _spans(lit: pd.Series) -> list[list[str]]:
    """连续亮着的每一段：首日与末日。"""
    values = np.concatenate([[False], lit.to_numpy(bool), [False]])
    edges = np.flatnonzero(values[1:] != values[:-1])
    return [[lit.index[a].date().isoformat(), lit.index[b - 1].date().isoformat()] for a, b in zip(edges[::2], edges[1::2])]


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


def _fragile_record(P: pd.DataFrame, score: pd.Series) -> dict | None:
    low = forward_outcomes(P["all"])["low"]
    known = low.notna() & (P.index >= OUT_OF_SAMPLE)
    now, base = _rate(low <= FRAGILE_FALL, known & (score >= FRAGILE_THRESHOLD))[1], _rate(low <= FRAGILE_FALL, known)[1]
    return None if now is None else {"active_pct": now, "base_pct": base}


def snapshot(P: pd.DataFrame) -> dict:
    parts = fragility(P)
    entries, together = evaluate(P)
    last = parts.iloc[-1]
    view = P[P.index >= OUT_OF_SAMPLE]
    # 面板里的次日数据滞后了一天，展示时放回它自己的日期
    shown = P[["margin_bal", *[f"etf_{c}" for c in ETFS]]].shift(-1)[P.index >= OUT_OF_SAMPLE]
    etf = shown[[f"etf_{c}" for c in ETFS]].sum(axis=1, min_count=len(ETFS))
    return {
        "as_of": P.index[-1].date().isoformat(),
        "fragility": {"score": None if pd.isna(last["score"]) else int(100 * float(last["score"]) + 1e-9),  # 向下取整，避免 74.6 显示成 75
                      "threshold": round(100 * FRAGILE_THRESHOLD), "record": _fragile_record(P, parts["score"]),
                      "parts": [{"id": k, "name": n, "percentile": None if pd.isna(last[k]) else round(100 * float(last[k]))}
                                for k, n in (("downside", "下行波动"), ("trend", "跌破 120 日均线幅度"),
                                             ("breadth", "行业普跌程度"), ("illiquidity", "小盘流动性紧张"))]},
        "signals": entries,
        "together": together,
        "readings": readings(P),
        "history": {"day": [d.date().isoformat() for d in view.index], "sh": _column(view["sh"], 1), "all": _column(view["all"], 1),
                    "margin": _column(shown["margin_bal"], 0), "etf": _column(etf, 1),
                    "fragility": _column(np.floor(100 * parts.loc[view.index, "score"] + 1e-9), 0)},
    }
