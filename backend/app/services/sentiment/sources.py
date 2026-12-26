"""公开数据源：中证指数官网、东方财富数据中心、上交所。只做抓取与解析，不做计算。

乐咕乐股的 robots.txt 禁止自动访问其数据接口，因此不使用。
"""
from __future__ import annotations

import time
from datetime import date, timedelta

import httpx

SECTORS = {"000986": "s_energy", "000987": "s_mat", "000988": "s_ind", "000989": "s_disc", "000990": "s_staple",
           "000991": "s_health", "000992": "s_fin", "000993": "s_it", "000994": "s_tel", "000995": "s_util"}
INDEXES = {"000985": "all", "000001": "sh", "000300": "hs300", "000852": "zz1000", "H30269": "divlv", **SECTORS,
           "932000": "zz2000"}
OPTIONAL = {"932000"}  # 只有试用信号用到：排在最后，取不到不算失败，下个时点再取
# 512100 在 2022-09 做过份额合并，历史份额不可比，故不纳入
ETFS = ("510300", "510050", "510500")
HISTORY_START = date(2005, 1, 4)

CSI_URL = "https://www.csindex.com.cn/csindex-home/perf/index-perf"
EM_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
EM_YIELD_URL = "https://datacenter.eastmoney.com/api/data/get"
SSE_URL = "https://query.sse.com.cn/commonQuery.do"
EM_NO_ROWS = 9201  # 东方财富：查询正常，只是没有符合条件的数据

# 中证官网会对连续请求短暂限流，拒绝后需要等得更久才会恢复
BACKOFF = (3, 30, 90)
CSI_PAUSE = 10

Rows = list[tuple[str, date, float]]


def client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(40, connect=10), headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=False)


def _get(http: httpx.Client, url: str, params: dict, headers: dict | None = None) -> dict:
    for attempt in range(len(BACKOFF) + 1):
        try:
            response = http.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            if attempt == len(BACKOFF):
                raise
            time.sleep(BACKOFF[attempt])
    raise AssertionError("unreachable")


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def parse_index(name: str, items: list[dict]) -> Rows:
    rows: Rows = []
    for item in items:
        amount, close = _num(item.get("tradingValue")), _num(item.get("close"))
        if not amount or not close:  # 元旦等非交易日占位行没有成交额
            continue
        d = item["tradeDate"]
        day = date(int(d[:4]), int(d[4:6]), int(d[6:8]))
        rows += [(name, day, close), (f"amt_{name}", day, amount)]
        pe = _num(item.get("peg"))  # 官网字段名为 peg，实际是滚动市盈率
        if name == "all" and pe:
            rows.append(("pe_all", day, pe))
    return rows


def fetch_index(http: httpx.Client, code: str, start: date, end: date) -> Rows:
    # 官网按请求次数限流，而不看区间长短，所以整段历史一次取回
    data = _get(http, CSI_URL, {"indexCode": code, "startDate": f"{start:%Y%m%d}", "endDate": f"{end:%Y%m%d}"})
    rows = parse_index(INDEXES[code], data.get("data") or [])
    # 半个月以上不可能没有交易日；空结果多半是限流，入库会留下补不回来的缺口
    if not rows and (end - start).days >= 15:
        raise ValueError("empty CSI response")
    time.sleep(CSI_PAUSE)
    return rows


def parse_eastmoney(items: list[dict], date_key: str, fields: dict[str, tuple[str, float]]) -> Rows:
    rows: Rows = []
    for item in items:
        day = date.fromisoformat(item[date_key][:10])
        for series, (key, scale) in fields.items():
            value = _num(item.get(key))
            if value is not None:
                rows.append((series, day, value / scale))
    return rows


MARGIN_FIELDS = {"margin_bal": ("RZYE", 1e8)}
MARGIN_DAILY_FIELDS = {"margin_trade_share": ("TRADE_AMT_RATIO", 1), "guarantee_ratio": ("AVG_GUARANTEE_RATIO", 1)}
YIELD_FIELDS = {"cn2y": ("EMM00588704", 1), "cn10y": ("EMM00166466", 1)}


def _eastmoney_pages(http: httpx.Client, url: str, params: dict, page_key: str, date_key: str, since: date) -> list[dict]:
    """按日期倒序翻页，翻到 since 为止。"""
    items: list[dict] = []
    page = 1
    while True:
        result = _get(http, url, {**params, page_key: page}).get("result")
        if not result:
            raise ValueError("empty Eastmoney result")
        items += result["data"]
        if page >= result["pages"] or date.fromisoformat(result["data"][-1][date_key][:10]) < since:
            return items
        page += 1
        time.sleep(0.3)


def fetch_margin(http: httpx.Client, since: date) -> Rows:
    rows: Rows = []
    for report, key, fields in (("RPTA_RZRQ_LSHJ", "DIM_DATE", MARGIN_FIELDS),
                                ("RPTA_WEB_MARGIN_DAILYTRADE", "STATISTICS_DATE", MARGIN_DAILY_FIELDS)):
        params = {"reportName": report, "columns": "ALL", "source": "WEB", "client": "WEB", "pageSize": 500,
                  "sortColumns": key, "sortTypes": -1}
        rows += parse_eastmoney(_eastmoney_pages(http, EM_URL, params, "pageNumber", key, since), key, fields)
    return rows


def fetch_yield(http: httpx.Client, since: date) -> Rows:
    params = {"type": "RPTA_WEB_TREASURYYIELD", "sty": "ALL", "st": "SOLAR_DATE", "sr": -1, "ps": 500}
    return parse_eastmoney(_eastmoney_pages(http, EM_YIELD_URL, params, "p", "SOLAR_DATE", since), "SOLAR_DATE", YIELD_FIELDS)


def parse_hot_list(items: list[dict], since: date) -> Rows:
    """龙虎榜每日买卖总额（亿元）。同一股票同日多次上榜只计编号最小的一条，与研究口径一致。"""
    first: dict[tuple[str, str], dict] = {}
    for item in sorted(items, key=lambda r: r["TRADE_ID"]):
        first.setdefault((item["TRADE_DATE"], item["SECURITY_CODE"]), item)
    total: dict[date, float] = {}
    for (day_text, _), item in first.items():
        day = date.fromisoformat(day_text[:10])
        if day >= since:  # 更早的一天可能只取到一半
            amount = (_num(item["BILLBOARD_BUY_AMT"]) or 0) + (_num(item["BILLBOARD_SELL_AMT"]) or 0)
            total[day] = total.get(day, 0.0) + amount / 1e8
    return [("lhb_amt", day, value) for day, value in sorted(total.items())]


def fetch_hot_list(http: httpx.Client, since: date) -> Rows:
    params = {"reportName": "RPT_DAILYBILLBOARD_DETAILSNEW", "pageSize": 500,
              "columns": "TRADE_DATE,TRADE_ID,SECURITY_CODE,BILLBOARD_BUY_AMT,BILLBOARD_SELL_AMT",
              "sortColumns": "TRADE_DATE,TRADE_ID", "sortTypes": "-1,-1"}
    return parse_hot_list(_eastmoney_pages(http, EM_URL, params, "pageNumber", "TRADE_DATE", since), since)


def fetch_breadth(http: httpx.Client, day: date) -> Rows:
    """沪深个股总数，以及当天跌 5% 以上的占多少（%）。北交所涨跌幅限制不同，不算在内。当天的还没公布时返回空。"""
    def count(extra: str = "") -> int:
        body = _get(http, EM_URL, {"reportName": "RPT_VALUEANALYSIS_DET", "columns": "SECURITY_CODE", "source": "WEB", "client": "WEB",
                                   "pageSize": 1, "filter": f"(TRADE_DATE='{day}')(TRADE_MARKET<>\"069001017\"){extra}"})
        if not body.get("result") and body.get("code") != EM_NO_ROWS:
            raise ValueError("Eastmoney count failed")
        return body["result"]["count"] if body.get("result") else 0

    total = count()
    return [("stocks", day, total), ("down5", day, 100 * count("(CHANGE_RATE<-5)") / total)] if total else []


def fetch_moves(http: httpx.Client, day: date) -> tuple[int, dict[str, float]]:
    """名单上的沪深个股总数，以及各股票当天的涨跌幅（%）。当天的还没公布时返回 0 和空。

    停牌的股票接口也列出来，涨跌幅记成 0，分不出来，所以没涨没跌的一律当作没成交。ST 和退市整理的不要。"""
    items: list[dict] = []
    page = 1
    while True:
        body = _get(http, EM_URL, {"reportName": "RPT_VALUEANALYSIS_DET", "columns": "SECURITY_CODE,SECURITY_NAME_ABBR,CHANGE_RATE",
                                   "source": "WEB", "client": "WEB", "pageSize": 5000, "pageNumber": page, "sortColumns": "SECURITY_CODE",
                                   "sortTypes": 1, "filter": f"(TRADE_DATE='{day}')(TRADE_MARKET<>\"069001017\")"})
        result = body.get("result")
        if not result:
            if items or body.get("code") != EM_NO_ROWS:
                raise ValueError("Eastmoney list failed")
            return 0, {}
        items += result["data"]
        if page >= result["pages"]:
            break
        page += 1
        time.sleep(0.3)
    if len(items) != result["count"]:
        raise ValueError("Eastmoney list incomplete")
    return len(items), {r["SECURITY_CODE"]: round(move, 4) for r in items if (move := _num(r["CHANGE_RATE"]))
                        and not any(mark in (r["SECURITY_NAME_ABBR"] or "") for mark in ("ST", "退"))}


def fetch_etf_shares(http: httpx.Client, day: date) -> Rows:
    data = _get(http, SSE_URL, {"isPagination": "true", "pageHelp.pageSize": 2000, "pageHelp.pageNo": 1,
                                "sqlId": "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L", "STAT_DATE": day.isoformat()},
                {"Referer": "https://www.sse.com.cn/"})
    # TOT_VOL 单位为万份，统一换算成亿份
    rows = [(f"etf_{r['SEC_CODE']}", day, float(r["TOT_VOL"]) / 1e4)
            for r in data.get("result") or [] if r["SEC_CODE"] in ETFS]
    return rows if len(rows) == len(ETFS) else []  # 不完整的一天不入库，下次再取
