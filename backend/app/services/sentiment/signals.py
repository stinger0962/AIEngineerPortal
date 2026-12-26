"""信号与读数的纯计算。规则与参数在检验前冻结，修改任何参数都必须重新做样本外检验。

研究过程与完整结果见 docs/superpowers/specs/2026-12-22-ashare-sentiment-design.md。
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from app.services.sentiment.sources import ETFS, SECTORS

SECTOR_NAMES = list(SECTORS.values())
COOLDOWN = 60
HORIZON = 60
OUT_OF_SAMPLE = pd.Timestamp("2019-01-01")
EARLIER = pd.Timestamp("2006-02-01")  # 更早的数据不够算一年高点
BIG = 10.0  # 三个月内从高点回撤（或从低点反弹）满 10% 才算一次大的
AHEAD = 3.0  # 掉头之前先走反这么多，才算信号来早了
LIT = 20  # 一种信号出现后，在时间轴上算亮 20 个交易日
TOGETHER = 3  # 同时亮着这么多种见顶信号，算一次组合信号
# 两融、龙虎榜、ETF 份额、中债收益率在次日才能稳定取到，进入面板时统一滞后一个交易日。
LAGGED = ["margin_bal", "lhb_amt", "cn2y", "margin_trade_share", "guarantee_ratio", "cn10y", *[f"etf_{c}" for c in ETFS]]

ETF_SPLIT = (pd.Timestamp("2022-08-26"), 1.14539)  # 510500 当天每份拆成 1.14539 份，之前的份额要换算，否则图上会凭空多出一跳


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
    for name in ("pe_all", "zz2000", "down5", "chase_made", "chase_lost"):
        if name not in panel:
            panel[name] = np.nan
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


def half_crash(P: pd.DataFrame) -> pd.Series:
    """当天跌 5% 以上的沪深个股超过一半。"""
    return P["down5"] > 50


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


def alike_rank(P: pd.DataFrame) -> pd.Series:
    """十个行业与中证全指的 20 日平均相关系数，在近两年里的分位。"""
    move = np.log(P[["all", *SECTOR_NAMES]].ffill(limit=5)).diff()
    return _rank_500(move[SECTOR_NAMES].rolling(20).corr(move["all"]).mean(axis=1))


def falling_together(P: pd.DataFrame) -> pd.Series:
    """中证全指较一年高点低 10% 以上，且十个行业与它的 20 日平均相关系数处于近两年最高的 20%。"""
    close = P["all"].ffill(limit=5)
    return (alike_rank(P) > 0.8) & (close <= 0.9 * close.rolling(250, min_periods=200).max())


def _below_high(close: pd.Series, days: int = 120) -> pd.Series:
    return close / close.rolling(days, min_periods=days // 2).max() - 1


def volume_stall(P: pd.DataFrame) -> pd.Series:
    """成交额增幅远超涨幅应有的水平，大盘离一年高点不足 15%。"""
    Q = P[["all", "amt_all"]].ffill(limit=5)
    churn = _surprise(np.log(Q["amt_all"].rolling(20).mean()).diff(20), np.log(Q["all"]).diff(20))
    return (churn > 1) & (Q["all"] > 0.85 * Q["all"].rolling(250, min_periods=200).max())


def small_cap_ebb(P: pd.DataFrame) -> pd.Series:
    """中证 1000 的 5 日成交占比，近 20 日内到过近一年最高的两成，如今已低于 20 日平均；大盘离 120 日高点不足 5%。"""
    Q = P[["all", "amt_zz1000", "amt_all"]].ffill(limit=5)

    def share(n):
        return Q["amt_zz1000"].rolling(n).mean() / Q["amt_all"].rolling(n).mean()

    crowded = share(5).rolling(250, min_periods=125).rank(pct=True) > 0.8
    return (crowded.astype(float).rolling(20, min_periods=1).max() > 0) & (share(5) < share(20)) & (_below_high(Q["all"]) > -0.05)


def chase_wins(P: pd.DataFrame) -> pd.Series:
    """今天之前 20 个交易日里个股创 120 日新高的笔数，到今天亏着的不超过三分之一；大盘离 120 日高点不超过 5%。"""
    close = P["all"].ffill(limit=5)
    return (P["chase_made"] >= 20) & (3 * P["chase_lost"] <= P["chase_made"]) & (close >= 0.95 * close.rolling(120, min_periods=96).max())


def small_cap_rout(P: pd.DataFrame) -> pd.Series:
    """中证 2000 近 20 日相对沪深 300 的表现，处于近两年最差的一成；大盘比 120 日高点低 8% 以上。"""
    Q = P[["all", "zz2000", "hs300"]].ffill(limit=5)
    return (_rank_500(np.log(Q["zz2000"] / Q["hs300"]).diff(20)) < 0.1) & (_below_high(Q["all"]) < -0.08)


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


# name 和 plain 写给普通股民看，网页和邮件共用；rule 是准确规则。mails：出现时单独发邮件，其余写进周报。
# kind 为 trial 的在试用：只在网页上单独列出和记账，不算进共振，也不写进任何邮件。since 是开始试用的日子，之后出现的单独记账。
# older：网站的数据不够早，更早的成绩是研究时用别的数据算好的，只在卡片上列出来。
# one_day：只看当天，三个月内可能再次达到条件。这些天不计入命中率，另外数出来。
SIGNALS = [
    {"id": "lowvol_neglect", "name": "红利股遭冷落", "leans": "down", "kind": "main", "mails": True, "needs": ("amt_divlv",),
     "plain": "大盘接近半年高点，成交往小盘股里挤，高分红、波动小的股票少有人理，说明大家胆子正大。",
     "rule": "中证全指距 120 日高点不足 3%，同时红利低波与中证 1000 的成交额之比，处在近一年最低的一成。"},
    {"id": "top_combo", "name": "见顶信号共振", "leans": "down", "kind": "combo", "mails": True, "needs": (),
     "plain": "见顶信号每出现一次，就算亮一个月。同时亮着三个及以上，就是共振。",
     "rule": "见顶信号出现后算亮 20 个交易日，同一天亮着 3 个及以上。"},
    {"id": "narrow_churn", "name": "少数板块硬撑", "leans": "down", "kind": "lane", "mails": False, "needs": ("amt_all",),
     "plain": "大盘还在高位，靠的是少数几个板块，多数板块早就跌下来了。成交放得很大，涨幅却跟不上。",
     "rule": "近 40 日内，中证全指距一年高点不足 5%，且它与十个行业平均高度之差处于近两年最高的 30%；如今 20 日成交额增幅比按涨幅推算的高 1 个标准差以上，且距一年高点仍不足 10%。"},
    {"id": "small_vs_bond", "name": "小盘强，国债也强", "leans": "down", "kind": "lane", "mails": False, "needs": ("cn10y",),
     "plain": "近三个月小盘股明显跑赢大盘股，国债也在涨（利率在降）。买小盘股的在冒险，买国债的在避险，两拨资金的看法正好相反。",
     "rule": "中证 1000 相对沪深 300 的 60 日涨幅处于近两年最高的 25%，同时十年期国债收益率低于 60 个交易日前。"},
    {"id": "speculative_heat", "name": "题材炒作过热", "leans": "down", "kind": "main", "mails": True, "needs": ("lhb_amt", "cn2y"),
     "plain": "龙虎榜成交、小盘股热度和大盘波动合起来看，处在近两年高位，短期利率还在往下走。题材炒得正热，市场上的钱也松。",
     "rule": "龙虎榜成交占比、小盘成交热度、小盘相对涨幅和市场波动四项的近两年分位数均值高于 65，同时两年期国债收益率低于 60 个交易日前。"},
    {"id": "froth_crack", "name": "热点未退，大盘先跌", "leans": "down", "kind": "lane", "mails": False, "needs": ("lhb_amt",),
     "plain": "小盘股、科技股和游资都还活跃，大盘却已经跌破 30 日均线。",
     "rule": "中证 1000 相对沪深 300 的 60 日涨幅、信息技术相对全市场的 60 日涨幅、龙虎榜成交占比三项的近两年分位数均值高于 70，同时中证全指低于 30 日均线。"},
    {"id": "small_cap_surge", "name": "资金涌向小盘股", "leans": "down", "kind": "lane", "mails": False, "needs": ("amt_zz1000",),
     "plain": "小盘股在全市场成交里的占比，比过去一年的平均水平高出一大截，近两年少见。",
     "rule": "中证 1000 的成交占比偏离自身一年均值的程度，达到近两年最高的 5%。"},
    {"id": "margin_divergence", "name": "两融新高，股指没跟上", "leans": "down", "kind": "lane", "mails": False, "needs": ("margin_bal",),
     "plain": "融资余额创一年新高，上证指数却比一年高点低 5% 以上。借来炒股的钱越来越多，指数却没涨回去。",
     "rule": "融资余额创一年新高，同时上证指数比一年高点低 5% 以上。"},
    {"id": "half_crash", "name": "半数股票跌超 5%", "leans": "up", "kind": "main", "mails": True, "needs": ("down5",),
     "plain": "一天之内，沪深两市超过一半的股票跌了 5% 以上。",
     "rule": "沪深两市当天跌幅超过 5% 的个股，多于全部个股的一半，北交所不算。这项数据从 2018 年开始有。",
     "one_day": True},
    {"id": "margin_absorbed", "name": "融资撤退，大盘反涨", "leans": "up", "kind": "lane", "mails": False, "needs": ("margin_bal",),
     "plain": "大盘已经跌了不少，这一周融资客还在大幅减仓，指数却涨了，说明有别的资金接了过去。",
     "rule": "中证全指比 120 日高点低 10% 以上，近 5 日上涨，而融资余额近 5 日减少 2% 以上（均按对数涨跌幅算）。"},
    {"id": "refuge_sold", "name": "防御板块补跌", "leans": "up", "kind": "lane", "mails": False, "needs": ("s_staple", "s_health", "s_util"),
     "plain": "大盘大跌之后继续下挫，连食品、医药、水电这些抗跌的板块也扛不住了。",
     "rule": "中证全指比一年高点低 15% 以上，且 20 日内又跌 5% 以上（按对数涨跌幅算）；同时消费、医药、公用事业相对全市场的表现，比按近两年关系推算的低 1.5 个标准差以上。"},
    {"id": "falling_together", "name": "泥沙俱下", "leans": "up", "kind": "main", "mails": True, "needs": ("all",),
     "plain": "大盘比一年高点低 10% 以上，各个板块不分好坏，齐涨齐跌。",
     "rule": "十个行业与中证全指的 20 日相关系数取平均，处于近两年最高的 20%，同时中证全指比一年高点低 10% 以上。"},
    {"id": "volume_stall", "name": "放量滞涨", "leans": "down", "kind": "trial", "since": "2026-12-25", "mails": False, "needs": ("amt_all",),
     "plain": "跟大盘这段涨跌比，成交多得反常，这时离一年高点还不远。",
     "rule": "20 日成交额增幅比按 20 日涨幅推算的高 1 个标准差以上（按近两年的关系推算），且中证全指距一年高点不足 15%。"},
    {"id": "small_cap_ebb", "name": "小盘成交退潮", "leans": "down", "kind": "trial", "since": "2026-12-25", "mails": False, "needs": ("amt_zz1000",),
     "plain": "前阵子成交往小盘股里挤，最近开始往外退，大盘离半年高点还不远。",
     "rule": "中证 1000 的 5 日成交占比，近 20 日内到过近一年最高的两成，如今已低于 20 日占比；同时中证全指距 120 日高点不足 5%。"},
    {"id": "chase_wins", "name": "追高就赚钱", "leans": "down", "kind": "trial", "since": "2026-12-27", "mails": False, "needs": ("chase_made", "chase_lost"),
     "plain": "假如近一个月里，股票每创一次半年新高就买一笔，到现在每三笔至少有两笔还赚着，大盘也在半年高点附近。追高都这么容易赚，行情已经很热了。",
     "rule": "今天之前的 20 个交易日里，股票每有一天收盘创 120 日新高，就按那天的收盘价记一笔，价格都按复权算。到今天，亏着的不超过总笔数的三分之一，总数不少于 20 笔，同时中证全指距 120 日高点不超过 5%。北交所、ST 和退市整理的股票不算，近 120 个交易日成交不满 96 天的不算，记账那天或今天停牌、没涨没跌的也不算。网站用的个股数据从 2018 年开始有，2006 到 2018 年的次数是用另一份历史数据算的。",
     "older": {"from": 2006, "n": 11, "hits": 4, "base_pct": 54}},
    {"id": "small_cap_rout", "name": "小盘股跌得更狠", "leans": "up", "kind": "trial", "since": "2026-12-25", "mails": False, "needs": ("zz2000",),
     "plain": "大盘已经跌了一截，近一个月小盘股远远跑输大盘股。",
     "rule": "中证 2000 相对沪深 300 的 20 日表现，处于近两年最差的一成，同时中证全指比 120 日高点低 8% 以上。中证 2000 在 2023 年 8 月才发布，更早的点位是编制方回算的。"},
]
SPECS = {s["id"]: s for s in SIGNALS}


def lanes(P: pd.DataFrame) -> dict[str, pd.Series]:
    rules = {"lowvol_neglect": lowvol_neglect, "narrow_churn": narrow_churn, "small_vs_bond": small_vs_bond, "speculative_heat": speculative_heat,
             "froth_crack": froth_crack, "small_cap_surge": small_cap_surge, "margin_divergence": margin_divergence,
             "half_crash": half_crash, "margin_absorbed": margin_absorbed, "refuge_sold": refuge_sold, "falling_together": falling_together,
             "volume_stall": volume_stall, "small_cap_ebb": small_cap_ebb, "chase_wins": chase_wins, "small_cap_rout": small_cap_rout}
    # 末尾几天数据还没到的，不拿旧值推算，一律当作没亮；中间偶尔缺一两天不受影响
    return {key: rule(P).fillna(False).astype(bool) & P[list(SPECS[key]["needs"])].bfill().notna().all(axis=1) for key, rule in rules.items()}


def lit_count(active: dict[str, pd.Series]) -> pd.Series:
    """同一天亮着几种见顶信号，试用的不算。"""
    return sum(lately(a).astype(int) for key, a in active.items() if _counts(key))


def _counts(key: str) -> bool:
    return SPECS[key]["leans"] == "down" and SPECS[key]["kind"] != "trial"


def top_combo(P: pd.DataFrame) -> pd.Series:
    return lit_count(lanes(P)) >= TOGETHER


def _known_now(P: pd.DataFrame, needs: tuple[str, ...]) -> bool:
    return bool(P[list(needs)].iloc[-1].notna().all())


def _first_year(P: pd.DataFrame, needs: tuple[str, ...]) -> int:
    """用到的数据从哪年开始连续有；最早算 2006 年。官网会在请求的起始日补一行占位数据，不能算作开头。"""
    steady = P[["all", *needs]].notna().all(axis=1).rolling(20).sum() >= 15
    return max(EARLIER.year, P.index[steady.to_numpy().argmax()].year)


def _rate(hit: pd.Series, where: pd.Series) -> tuple[int, int | None]:
    n = int(where.sum())
    return n, round(100 * float(hit[where].mean())) if n else None


def settle(row: pd.Series) -> dict:
    """一次信号满三个月后的结果；还没满时都是 None。"""
    if pd.isna(row["swing"]):
        return {"swing": None, "early": None, "net": None, "turn_day": None, "hit": None}
    return {"swing": round(float(row["swing"]), 1), "early": round(float(row["early"]), 1), "net": round(float(row["net"]), 1),
            "turn_day": int(row["turn_day"]), "hit": bool(row["swing"] >= BIG)}


def _temper(firings: list[dict], start: int, worst: float) -> dict | None:
    """命中的那些次，大盘先反着走了多少才掉头。一半以上先走反 AHEAD，就算偏早（leads）。

    看 2019 年以来的；命中不满 5 次的，连更早的一起看。worst 是历次（含落空）三个月里走反最多的幅度。"""
    good = [f for f in firings if f["hit"]]
    if not good:
        return None
    late = [f for f in good if f["day"] >= f"{OUT_OF_SAMPLE.year}"]
    since, good = (OUT_OF_SAMPLE.year, late) if len(late) >= 5 else (start, good)
    ahead = sum(f["early"] >= AHEAD for f in good)
    return {"since": since, "hits": len(good), "ahead": ahead, "leads": 2 * ahead > len(good),
            "turn_day": max(1, round(float(np.median([f["turn_day"] for f in good])))), "worst": round(worst, 1)}


def evaluate(P: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """返回全部信号，以及“同时亮几种见顶信号”对应的回撤比例。"""
    active = lanes(P)
    count = lit_count(active)
    now = {key: _known_now(P, SPECS[key]["needs"]) for key in active}
    down_known = all(now[key] for key in active if _counts(key))
    # 有的数据没到时，凑不够三种不能说没有；已经凑够了就是真的
    now["top_combo"] = down_known or bool(count.iloc[-1] >= TOGETHER)
    active["top_combo"] = count >= TOGETHER
    outcome = {leans: paths(P["all"], leans) for leans in ("down", "up")}
    periods = {"record": P.index >= OUT_OF_SAMPLE, "earlier": (P.index >= EARLIER) & (P.index < OUT_OF_SAMPLE)}
    view = P.index[P.index >= OUT_OF_SAMPLE]
    result = []
    for spec in SIGNALS:
        key, out = spec["id"], outcome[spec["leans"]]
        known, hit = out["swing"].notna(), out["swing"] >= BIG
        fired = [i for i in onsets(active[key]) if P.index[i] >= EARLIER]
        firings = [{"day": P.index[i].date().isoformat(), "end": P.index[min(i + HORIZON + 1, len(P) - 1)].date().isoformat(),
                    **settle(out.iloc[i])} for i in fired]
        entry = {**{k: spec[k] for k in ("id", "name", "plain", "rule", "leans", "kind", "mails")},
                 "active": bool(active[key].iloc[-1]) if now[key] else None, "firings": firings}
        start = _first_year(P, spec["needs"])  # 数据晚的信号，平时的概率也从那年算起
        for name, period in periods.items():
            settled = [f for i, f in zip(fired, firings) if period[i] and f["hit"] is not None]
            entry[name] = {"n": len(settled), "hits": sum(f["hit"] for f in settled), "base_pct": _rate(hit, known & period & (P.index.year >= start))[1]}
        entry["earlier"]["from"] = start
        if spec.get("older"):
            entry["older"] = spec["older"]
        if spec.get("one_day"):
            again = active[key] & known & periods["record"]
            again.iloc[fired] = False
            met = P.index[active[key]]
            entry["again"] = {"days": int(again.sum()), "misses": int((again & ~hit).sum()), "last": met[-1].date().isoformat() if len(met) else None}
        if spec["kind"] == "trial":
            tried = [f for f in firings if f["day"] > spec["since"]]
            entry["trial"] = {"since": spec["since"], "seen": len(tried), "n": sum(f["hit"] is not None for f in tried), "hits": sum(bool(f["hit"]) for f in tried)}
        entry["temper"] = _temper(firings, start, float(out["against"].iloc[fired].max()))
        shown = active[key] if spec["kind"] == "combo" else lately(active[key])
        entry["lit"] = _spans(shown[view])
        result.append(entry)
    down = outcome["down"]["swing"]
    table = []
    for k in range(TOGETHER + 1):
        same = (count >= k) if k == TOGETHER else (count == k)
        row = {"count": k, "more": k == TOGETHER}
        for name, period in periods.items():
            n, pct = _rate(down >= BIG, same & down.notna() & period)
            row[name] = {"days": n, "pct": pct}
        table.append(row)
    return result, table


def tally_again(again: dict) -> str:
    return f"命中 {again['days'] - again['misses']} 天" + (f"，落空 {again['misses']} 天" if again["misses"] else "")


def repeat(signal: dict, day: str, days: list[str]) -> str | None:
    """只看一天的信号，三个月内又达到条件：不另计次数，历史成绩也分开说。days：最近的交易日，比一个冷却期长。"""
    before = [f["day"] for f in signal["firings"] if f["day"] <= day]
    if not signal.get("again") or not before or before[-1] == day:
        return None
    if sum(before[-1] < d <= day for d in days) >= COOLDOWN:  # 提醒过的那天后来修订掉了，和更早那次离得远
        return None
    then, again = date.fromisoformat(before[-1]), signal["again"]
    past = f"2019 年以来，像这样没有另计的有 {again['days']} 天，{tally_again(again)}，平时的概率是 {signal['record']['base_pct']}%。" if again["days"] else ""
    return f"离 {then.month} 月 {then.day} 日那次不满三个月，没有另计次数。{past}"


def _spans(lit: pd.Series) -> list[list[str]]:
    """连续亮着的每一段：首日与末日。"""
    values = np.concatenate([[False], lit.to_numpy(bool), [False]])
    edges = np.flatnonzero(values[1:] != values[:-1])
    return [[lit.index[a].date().isoformat(), lit.index[b - 1].date().isoformat()] for a, b in zip(edges[::2], edges[1::2])]


def _pct_rank(s: pd.Series, window: int = 750) -> pd.Series:
    return s.rolling(window, min_periods=250).rank(pct=True)


BANDS = [("冷清", 0), ("偏冷", 20), ("适中", 40), ("偏热", 60), ("火热", 80)]  # 名称与下限

STRENGTHS = [("脆弱", 0), ("偏弱", 26), ("偏强", 50), ("强韧", 75)]  # 韧性 = 100 - 脆弱分


def _named(levels: list[tuple[str, int]], score: float) -> str:
    return [name for name, low in levels if score >= low][-1]


def heat_name(score: float) -> str:
    return _named(BANDS, score)


def strength_name(score: float) -> str:
    return _named(STRENGTHS, score)


def gauges(P: pd.DataFrame) -> dict[str, pd.Series]:
    ma20 = lambda s: s.rolling(20, min_periods=12).mean()  # noqa: E731
    return {"turnover": ma20(P["amt_all"]), "small_share": 100 * ma20(P["amt_zz1000"]) / ma20(P["amt_all"]),
            "margin_share": P["margin_trade_share"], "guarantee": P["guarantee_ratio"], "erp": 100 / P["pe_all"] - P["cn10y"]}


def temperature(P: pd.DataFrame) -> pd.DataFrame:
    """五项近三年分位数（0–100，越高越热）的 5 日均值，score 是五项的平均。

    只描述现状：它和过去一年的涨跌高度相关，对之后的涨跌没有可靠的预测力，所以不触发提醒。
    """
    ranks = {}
    for key, series in gauges(P).items():
        clean = series.dropna() * (-1 if key == "erp" else 1)  # 股债利差越小，股票越贵，算越热
        ranks[key] = (100 * _pct_rank(clean)).reindex(P.index).ffill(limit=10).rolling(5).mean()
    T = pd.DataFrame(ranks)
    T["score"] = T.mean(axis=1, skipna=False)
    return T


def heat_bands(P: pd.DataFrame, score: pd.Series) -> list[dict]:
    """处在每一档时，大盘和一年前比涨跌的中位数，以及比一年前高的日子占多少，用来说明这一档意味着什么。"""
    year = 100 * (P["all"] / P["all"].shift(250) - 1)
    known = score.notna() & year.notna()
    level = np.floor(score[known] + 1e-9)
    out = []
    for (name, low), high in zip(BANDS, [low for _, low in BANDS[1:]] + [101]):
        inside = (level >= low) & (level < high)
        past = year[known][inside]
        out.append({"name": name, "from": low, "year_pct": round(float(past.median())) if len(past) else None,
                    "up_pct": round(100 * float((past > 0).mean())) if len(past) else None})
    return out


def readings(P: pd.DataFrame, T: pd.DataFrame) -> list[dict]:
    """温度的五个组成部分：最新数值，和近三年里的位置（越高越热）。"""
    out = []
    for key, series in gauges(P).items():
        rank, clean = T[key].iloc[-1], series.dropna()
        out.append({"id": key, "value": None if pd.isna(rank) else round(float(clean.iloc[-1]), 2),
                    "percentile": None if pd.isna(rank) else round(float(rank))})
    return out


def etf_total(shown: pd.DataFrame) -> pd.Series:
    """三只 ETF 的总份额，亿份。缺任何一只就留空。"""
    funds = shown[[f"etf_{c}" for c in ETFS]].copy()
    funds.loc[funds.index < ETF_SPLIT[0], "etf_510500"] *= ETF_SPLIT[1]
    return funds.sum(axis=1, min_count=len(ETFS))


def money_facts(P: pd.DataFrame, margin: pd.Series, etf: pd.Series) -> dict:
    """两项资金和大盘的关系：大盘一个月涨（跌）满 5% 时，它们也在增（减）的日子占多少。"""
    move = P["all"].pct_change(20, fill_method=None)
    since = P.index >= OUT_OF_SAMPLE

    def share(series, up, where):
        change = series.pct_change(20, fill_method=None)
        where = where & change.notna() & move.notna()
        return round(100 * float(((change > 0) if up else (change < 0))[where].mean())) if where.any() else None

    return {"margin_rise": share(margin, True, since & (move >= 0.05)), "margin_fall": share(margin, False, since & (move <= -0.05)),
            "etf_fall": share(etf, True, move <= -0.05), "etf_any": share(etf, True, move.notna())}


def _column(series: pd.Series, digits: int) -> list[float | None]:
    return [None if pd.isna(v) else round(float(v), digits) for v in series]


def strength(score: pd.Series) -> pd.Series:
    """韧性，0–100 的整数，越高越稳。"""
    return (100 - 100 * score).round()


def _fragile_record(P: pd.DataFrame, firm: pd.Series) -> dict:
    """脆弱的日子之后三个月，大回撤和大反弹各占多少，和平时对照。口径与信号相同。"""
    out = {}
    for name, leans in (("fall", "down"), ("rise", "up")):
        swing = paths(P["all"], leans)["swing"]
        known = swing.notna() & (P.index >= OUT_OF_SAMPLE)
        out[name], out[f"{name}_base"] = _rate(swing >= BIG, known & (firm < STRENGTHS[1][1]))[1], _rate(swing >= BIG, known)[1]
    return out


def snapshot(P: pd.DataFrame) -> dict:
    parts = fragility(P)
    entries, together = evaluate(P)
    last, firm = parts.iloc[-1], strength(parts["score"])
    heat = temperature(P)
    hot = heat["score"].iloc[-1]
    recent = P.index >= OUT_OF_SAMPLE
    view = P[recent]
    # 面板里的次日数据滞后了一天，展示时放回它自己的日期
    shown = P[["margin_bal", *[f"etf_{c}" for c in ETFS]]].shift(-1)
    margin, etf = shown["margin_bal"], etf_total(shown)
    return {
        "as_of": P.index[-1].date().isoformat(),
        "fragility": {"strength": None if pd.isna(firm.iloc[-1]) else int(firm.iloc[-1]), "record": _fragile_record(P, firm),
                      "parts": [{"id": k, "name": n, "percentile": None if pd.isna(last[k]) else round(100 * float(last[k]))}
                                for k, n in (("downside", "下行波动"), ("trend", "跌破 120 日均线幅度"),
                                             ("breadth", "行业普跌程度"), ("illiquidity", "小盘流动性紧张"))]},
        "signals": entries,
        "together": together,
        "temperature": {"score": None if pd.isna(hot) else int(float(hot) + 1e-9), "bands": heat_bands(P, heat["score"]),
                        "strengths": [{"name": n, "from": low} for n, low in STRENGTHS]},
        "readings": readings(P, heat),
        "money": money_facts(P, margin, etf),
        "history": {"day": [d.date().isoformat() for d in view.index], "sh": _column(view["sh"], 1), "all": _column(view["all"], 1),
                    "margin": _column(margin[recent], 0), "etf": _column(etf[recent], 1),
                    "temperature": _column(np.floor(heat.loc[recent, "score"] + 1e-9), 0)},
    }
