"""追高赚没赚：股票每有一天收盘创半年新高就记一笔，看最近的这些笔数里，到今天还亏着的有多少。

个股每天的涨跌幅只存在服务器上（sentiment_stock_days），算出的笔数才进面板。历史笔数随代码发布，用的是同一个函数。
"""
from __future__ import annotations

import json
import zlib
from collections.abc import Iterable
from datetime import date

import numpy as np

HIGH = 120  # 新高看多少个交易日（含当天）
TRADED = 96  # 其中至少有这么多天成交过，新股和长期停牌的不算
ENTRIES = 20  # 只看今天之前这么多个交易日里记下的
WINDOW = HIGH + ENTRIES  # 算一天需要连续这么多个交易日的数据
TIED = 0.9999  # 收盘价由涨跌幅连乘得来，差这么一点仍算创了新高
EVEN = 0.99999  # 同理，回到买入价附近的不算亏


def pack(moves: dict[str, float]) -> bytes:
    return zlib.compress(json.dumps(moves, separators=(",", ":")).encode())


def unpack(data: bytes) -> dict[str, float]:
    return json.loads(zlib.decompress(data))


def tally(moves: Iterable[tuple[date, dict[str, float]]]) -> list[tuple[date, int, int]]:
    """moves：按日期排好的连续交易日，每天是各股票的涨跌幅（%）；当天没成交的股票不在里面。
    返回数据够算的每一天：日期、记了多少笔、到当天亏着多少笔。"""
    days: list[date] = []
    column: dict[str, int] = {}
    cells = []
    for day, listed in moves:  # 逐天转成数组，不把几十万个字符串同时留在内存里
        days.append(day)
        cells.append((np.array([column.setdefault(code, len(column)) for code in listed], int), np.array(list(listed.values()), float)))
    change = np.full((len(days), len(column)), np.nan)
    for row, (where, values) in zip(change, cells):
        row[where] = values
    traded = ~np.isnan(change)
    price = np.cumprod(1 + np.nan_to_num(change) / 100, axis=0)  # 停牌时价格不动
    price[~traded] = np.nan
    fresh = np.zeros_like(traded)
    for i in range(TRADED - 1, len(days)):
        window = slice(max(0, i - HIGH + 1), i + 1)
        known = traded[i] & (traded[window].sum(axis=0) >= TRADED)
        if known.any():
            fresh[i, known] = price[i, known] >= TIED * np.nanmax(price[window][:, known], axis=0)
    result = []
    for i in range(WINDOW - 1, len(days)):
        entries = fresh[i - ENTRIES:i] & traded[i]
        lost = entries & (price[i] < EVEN * price[i - ENTRIES:i])
        result.append((days[i], int(entries.sum()), int(lost.sum())))
    return result
