"""更新任务：抓取 → 入库 → 计算 → 记录新触发的信号 → 发信。

运行：python -m app.services.sentiment.update
任一数据源失败不会中断其他数据源；页面会显示各数据的最新日期。
"""
from __future__ import annotations

import csv
import gzip
import logging
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.entities import SentimentEvent, SentimentPoint, SentimentSnapshot, SentimentStockDay
from app.services.sentiment import chase, near, signals, sources, stats, subscriptions, weekly

logger = logging.getLogger(__name__)
CST = timezone(timedelta(hours=8))
OVERLAP = timedelta(days=15)  # 每次重取最近几天，吸收数据源的事后修订
DAYS_PER_RUN = 40  # 只能按天查询的数据，每次最多补这么多天
LOOKBACK = timedelta(days=30)
WHOLE_LIST = 0.99  # 个股总数不到上一次的这么多，就是还没公布完
ETF_SEED = Path(__file__).with_name("etf_seed.csv.gz")
HOT_LIST_SEED = Path(__file__).with_name("lhb_seed.csv.gz")
BREADTH_SEED = Path(__file__).with_name("breadth_seed.csv.gz")
CHASE_SEED = Path(__file__).with_name("chase_seed.csv.gz")
STOCK_DAYS = chase.WINDOW + 40  # 个股每天的涨跌幅留这么多个交易日；停机不超过 40 个交易日，重启后都能补算
MOVES_BUDGET = 8 * 60  # 补个股数据最多花这么多秒，免得接口太慢时耽误后面的计算和发信


def upsert(db: Session, rows: sources.Rows) -> None:
    unique = {(s, d): v for s, d, v in rows}
    values = [{"series": s, "day": d, "value": v} for (s, d), v in unique.items()]
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    statement = insert(SentimentPoint)
    statement = statement.on_conflict_do_update(index_elements=["series", "day"], set_={"value": statement.excluded.value})
    for i in range(0, len(values), 5000):
        db.execute(statement, values[i:i + 5000])
    db.commit()


def last_day(db: Session, series: str) -> date | None:
    return db.scalar(select(func.max(SentimentPoint.day)).where(SentimentPoint.series == series))


def _since(db: Session, series: str) -> date:
    last = last_day(db, series)
    return last - OVERLAP if last else sources.HISTORY_START


def load_etf_seed(db: Session) -> None:
    if last_day(db, "etf_510300") or not ETF_SEED.exists():
        return
    with gzip.open(ETF_SEED, "rt") as handle:
        upsert(db, [(f"etf_{r['code']}", date.fromisoformat(r["day"]), float(r["shares"])) for r in csv.DictReader(handle)])


def load_hot_list_seed(db: Session) -> None:
    """龙虎榜历史有 27 万条明细，逐页回填太慢，改用按日汇总的种子数据。"""
    if last_day(db, "lhb_amt") or not HOT_LIST_SEED.exists():
        return
    with gzip.open(HOT_LIST_SEED, "rt") as handle:
        upsert(db, [("lhb_amt", date.fromisoformat(r["day"]), float(r["amount"])) for r in csv.DictReader(handle)])


def load_breadth_seed(db: Session) -> None:
    """每天跌 5% 以上的家数只能一天一天查，2018 年以来的历史随代码发布。"""
    if last_day(db, "down5") or not BREADTH_SEED.exists():
        return
    rows: sources.Rows = []
    with gzip.open(BREADTH_SEED, "rt") as handle:
        for r in csv.DictReader(handle):
            day, stocks, fell = date.fromisoformat(r["day"]), int(r["stocks"]), int(r["fell"])
            rows += [("stocks", day, stocks), ("down5", day, 100 * fell / stocks)]
    upsert(db, rows)


def load_chase_seed(db: Session) -> None:
    """追高记了多少笔、亏着多少笔。历史要用几年的个股数据才算得出，随代码发布算好的笔数。只补库里没有的日子。"""
    have = set(db.scalars(select(SentimentPoint.day).where(SentimentPoint.series == "chase_lost")))
    with gzip.open(CHASE_SEED, "rt") as handle:
        upsert(db, [(name, day, int(r[key])) for r in csv.DictReader(handle) if (day := date.fromisoformat(r["day"])) not in have
                    for name, key in (("chase_made", "made"), ("chase_lost", "lost"))])


def _trading_days(db: Session, end: date, n: int) -> list[date]:
    return sorted(db.scalars(select(SentimentPoint.day).where(SentimentPoint.series == "all", SentimentPoint.day <= end)
                             .order_by(SentimentPoint.day.desc()).limit(n)))


def store_moves(db: Session, http, day: date) -> None:
    """存下一天的个股涨跌幅。收盘后陆续入库，没到齐的先不要。"""
    listed, moves = sources.fetch_moves(http, day)
    before = db.scalar(select(SentimentPoint.value).where(SentimentPoint.series == "stocks", SentimentPoint.day <= day)
                       .order_by(SentimentPoint.day.desc()).limit(1))
    if listed and listed >= WHOLE_LIST * (before or 0):
        db.merge(SentimentStockDay(day=day, data=chase.pack(moves)))
        db.commit()


def chase_rows(db: Session, end: date) -> sources.Rows:
    """用存下的个股涨跌幅算出还没有的那几天，连同已有的最后一天。中间缺了哪天，就等补上再算。"""
    stored = dict(db.execute(select(SentimentStockDay.day, SentimentStockDay.data)).all())
    run: list[date] = []
    for day in reversed(_trading_days(db, end, STOCK_DAYS)):
        if day in stored:
            run.insert(0, day)
        elif run:
            break
    if len(run) < chase.WINDOW:
        return []
    since = last_day(db, "chase_made") or run[0]
    return [row for day, made, lost in chase.tally((d, chase.unpack(stored[d])) for d in run) if day >= since
            for row in (("chase_made", day, made), ("chase_lost", day, lost))]


def refresh_moves(db: Session, http, today: date) -> sources.Rows:
    """补齐最近这些交易日的个股涨跌幅，太旧的清掉。"""
    days = _trading_days(db, today, STOCK_DAYS)
    if days:
        db.execute(delete(SentimentStockDay).where(SentimentStockDay.day < days[0]))
        db.commit()
    have = set(db.scalars(select(SentimentStockDay.day)))
    stop = time.monotonic() + MOVES_BUDGET
    # 已有的最后一天重取一次，吸收收盘当晚的修订；先取新的，再往前补，没补完的下个时点接着补
    for day in [d for d in reversed(days) if d not in have or d == max(have)][:DAYS_PER_RUN]:
        if time.monotonic() > stop:
            break
        store_moves(db, http, day)
    return []


def missing_days(db: Session, series: str, base: str, end: date) -> list[date]:
    """base 有而 series 没有的日子。从 series 的最后一天再往前多看一段，补上此前漏掉的。"""
    since = min(last_day(db, series) or end, end) - LOOKBACK
    have = select(SentimentPoint.day).where(SentimentPoint.series == series)
    return list(db.scalars(select(SentimentPoint.day).where(
        SentimentPoint.series == base, SentimentPoint.day >= since, SentimentPoint.day <= end,
        SentimentPoint.day.not_in(have)).order_by(SentimentPoint.day)).all())[:DAYS_PER_RUN]


def fetch_breadth(db: Session, http, day: date) -> sources.Rows:
    """收盘后数据是陆续入库的，个股还没到齐就先不要，下次再取。"""
    rows = sources.fetch_breadth(http, day)
    before = db.scalar(select(SentimentPoint.value).where(SentimentPoint.series == "stocks", SentimentPoint.day < day)
                       .order_by(SentimentPoint.day.desc()).limit(1))
    return rows if rows and rows[0][2] >= WHOLE_LIST * (before or 0) else []


def refresh(db: Session, today: date) -> dict[str, str]:
    """返回抓取失败的数据源及错误类型。"""
    failed: dict[str, str] = {}

    def attempt(name: str, job) -> None:
        try:
            upsert(db, job())
        except Exception as exc:
            db.rollback()
            logger.warning("sentiment source %s failed: %s", name, type(exc).__name__)
            code = getattr(getattr(exc, "response", None), "status_code", "")
            failed[name] = f"{type(exc).__name__} {code}".strip()

    load_etf_seed(db)
    load_hot_list_seed(db)
    load_breadth_seed(db)
    load_chase_seed(db)
    with sources.client() as http:
        for code, name in sources.INDEXES.items():
            # 中证全指排在最前，用来得知最新交易日；已经到这一天的指数不再请求，重试时只补缺的
            if name != "all" and (have_day := last_day(db, name)) and have_day >= last_day(db, "all"):
                continue
            attempt(f"index:{code}", lambda c=code, n=name: sources.fetch_index(http, c, _since(db, n), today))
            if code in sources.OPTIONAL:
                failed.pop(f"index:{code}", None)
            if failed:  # 官网不可用时逐个重试会耗尽整次任务的时间，留待下次
                break
        attempt("margin", lambda: sources.fetch_margin(http, min(_since(db, "margin_bal"), _since(db, "guarantee_ratio"))))
        attempt("yield", lambda: sources.fetch_yield(http, min(_since(db, "cn2y"), _since(db, "cn10y"))))
        if last_day(db, "lhb_amt"):
            attempt("hot_list", lambda: sources.fetch_hot_list(http, _since(db, "lhb_amt")))
        # 已有的最后一天重取一次，吸收收盘当晚的修订
        newest = last_day(db, "down5")
        for day in [*([newest] if newest else []), *missing_days(db, "down5", "all", today)]:
            attempt("breadth", lambda d=day: fetch_breadth(db, http, d))
            if "breadth" in failed:
                break
        # 当天份额要到次日才公布
        for day in missing_days(db, "etf_510300", "sh", today - timedelta(days=1)):
            attempt("etf", lambda d=day: sources.fetch_etf_shares(http, d))
            if "etf" in failed:
                break
        # 只有试用信号用到：排在最后，取不到不算失败，下个时点再取
        attempt("moves", lambda: refresh_moves(db, http, today))
        attempt("chase", lambda: chase_rows(db, today))
        for name in ("moves", "chase"):
            failed.pop(name, None)
    return failed


def load_panel(db: Session) -> pd.DataFrame:
    rows = db.execute(select(SentimentPoint.series, SentimentPoint.day, SentimentPoint.value)).all()
    return signals.build_panel(pd.DataFrame(rows, columns=["series", "day", "value"]))


def email_body(signal: dict, day: str, url: str, together: list[str], repeated: str | None = None) -> str:
    """together：同方向、最近一个月里也亮着的其他信号。repeated：离上一次不满三个月、没有另计次数时的说明。"""
    down, record, earlier, temper = signal["leans"] == "down", signal["record"], signal["earlier"], signal["temper"]
    years = f"{earlier['from']} 到 2018 年" if earlier["from"] < 2018 else "2018 年"
    kind, big, against = ("见顶", "从高点回撤", "涨") if down else ("见底", "从低点反弹", "跌")
    early = (f"这个信号偏早，大盘往往先{against}一段才{'跌' if down else '涨'}。" if temper and temper["leads"]
             else f"{big[-2:]}未必马上来，中间可能先{against}一段。")
    rate = lambda r: int(100 * r["hits"] / r["n"] + 0.5) if r["n"] else 0  # noqa: E731
    again = signal.get("again")
    lines = [f"「{signal['name']}」信号出现（{day}）", signal["plain"], "",
             f"这是{kind}信号。过去它出现后三个月内，大盘{big} 10% 以上的概率比平时高。{early}",
             *([f"这次{repeated}"] if repeated else []),
             f"{'计入次数的，' if repeated else ''}2019 年以来有结果的 {record['n']} 次里，命中 {record['hits']} 次（{rate(record)}%），平时是 {record['base_pct']}%。"]
    if again and again["days"] and not repeated:
        lines.append(f"另有 {again['days']} 天也达到条件，离上一次不满三个月，没有计入。这 {again['days']} 天里{signals.tally_again(again)}。")
    if earlier["n"]:
        lines.append(f"{years}的 {earlier['n']} 次里，命中 {earlier['hits']} 次（{rate(earlier)}%），平时是 {earlier['base_pct']}%。")
    if temper:
        ahead = f"有 {temper['ahead']} 次先{against}了" if temper["ahead"] else f"没有一次先{against}"
        lines.append(f"{temper['since']} 年以来命中的 {temper['hits']} 次里，一半以上在 {temper['turn_day']} 个交易日内掉头{'下跌' if down else '上涨'}，{ahead} {signals.AHEAD:.0f}% 以上。"
                     f"连落空的也算上，{earlier['from']} 年以来{against}得最多的一次，三个月里{against}了 {temper['worst']}%。")
    if together:
        lines.append(f"最近一个月还出现过：{'、'.join(f'「{n}」' for n in together)}。")
    return "\n".join([*lines, "这些信号是对照历史挑出来的，今后的命中率很可能没有这么高。" + ("三个月内再出现，不另发邮件。" if again else "信号如果一直持续，大约三个月后再提醒一次。"),
                      "", f"查看数据：{url}/sentiment"])


def _together(entries: list[dict], signal: dict, today: str) -> list[str]:
    return [s["name"] for s in entries if s["id"] != signal["id"] and s["kind"] not in ("combo", "trial") and s["leans"] == signal["leans"]
            and s["lit"] and s["lit"][-1][1] == today]


def record_events(db: Session, payload: dict, days: list[str], live_since: str, settings: Settings) -> int:
    """只记录上线后、且发生在最近三个交易日内的触发。"""
    created = 0
    for signal in payload["signals"]:
        # active 为 None 表示最新数据还没到，此时的触发由旧值推算，等数据到了再判断
        if signal["active"] is None or not signal["firings"] or not signal["mails"]:
            continue
        # 只看一天的信号，离上一次不满三个月也可能从没提醒过，要不要发只看有没有发过
        met = [signal["firings"][-1]["day"], (signal.get("again") or {}).get("last")]
        day = next((d for d in met if d in days[-3:] and d > live_since), None)
        if day is None:
            continue
        # 数据修订可能让触发日前后挪动一两天，冷却期内视为同一次。只看一天的从那天往回数，免得过一两天又补发
        end = days.index(day) + 1 if signal.get("again") else len(days)
        window_start = date.fromisoformat(days[max(0, end - signals.COOLDOWN)])
        if db.scalar(select(SentimentEvent.id).where(SentimentEvent.signal_id == signal["id"], SentimentEvent.day >= window_start).limit(1)):
            continue
        repeated = signals.repeat(signal, day, days)
        past = "再次出现" if repeated else f"出现，2019 年以来 {signal['record']['n']} 次命中 {signal['record']['hits']} 次"
        db.add(SentimentEvent(signal_id=signal["id"], day=date.fromisoformat(day), subject=f"[A股情绪] 「{signal['name']}」信号{past}",
                              body=email_body(signal, day, settings.sentiment_public_url, _together(payload["signals"], signal, days[-1]), repeated)))
        created += 1
    db.commit()
    return created


def live_record(db: Session, panel: pd.DataFrame) -> list[dict]:
    """上线后真正提醒过的每一次及其结果。日期以当时提醒的为准，数据修订后也不改、不删。"""
    outcome = {leans: signals.paths(panel["all"], leans) for leans in ("down", "up")}
    days = [d.date() for d in panel.index]
    out = []
    for event in db.scalars(select(SentimentEvent).where(SentimentEvent.signal_id != weekly.KIND).order_by(SentimentEvent.day)):
        spec = signals.SPECS.get(event.signal_id)
        if spec is None:
            continue
        end, result = None, dict.fromkeys(("swing", "early", "net", "turn_day", "hit"))
        if event.day in days:
            i = days.index(event.day)
            end = days[min(i + signals.HORIZON + 1, len(days) - 1)].isoformat()
            result = signals.settle(outcome[spec["leans"]].iloc[i])
        out.append({"signal": event.signal_id, "day": event.day.isoformat(), "end": end, **result,
                    "published": (event.created_at + timedelta(hours=8)).date().isoformat()})
    return out


PARTIAL = 3  # 退出码：已正常算完，但有数据源没取到
FIRST_LOAD = [*sources.INDEXES.values(), "margin_bal", "cn2y", "lhb_amt", "etf_510300"]


def progress(db: Session) -> dict:
    """首次回填的进度，供页面在快照生成前显示。"""
    stored = set(db.scalars(select(SentimentPoint.series).where(SentimentPoint.series.in_(FIRST_LOAD)).distinct()))
    status = db.get(SentimentSnapshot, "status")
    return {"done": len(stored), "total": len(FIRST_LOAD), "failed": status.payload_json["failed"] if status else {}}


def record_crash(db: Session, reason: str) -> None:
    """更新进程没走完（报错、被杀、超时）时由定时器写入，下次运行会覆盖。"""
    status = db.get(SentimentSnapshot, "status")
    failed = {**(status.payload_json["failed"] if status else {}), "run": reason}
    db.merge(SentimentSnapshot(key="status", payload_json={"failed": failed}, updated_at=datetime.utcnow()))
    db.commit()


def run(db: Session, settings: Settings, today: date | None = None) -> dict:
    today = today or datetime.now(CST).date()
    errors = refresh(db, today)
    failed = list(errors)
    db.merge(SentimentSnapshot(key="status", payload_json={"failed": errors}, updated_at=datetime.utcnow()))
    db.commit()
    panel = load_panel(db)
    payload = signals.snapshot(panel)
    row = db.get(SentimentSnapshot, "latest")
    live_since = row.payload_json["live_since"] if row else payload["as_of"]
    payload["live_since"] = live_since
    payload["failed_sources"] = failed
    payload["source_days"] = {name: (d.isoformat() if (d := last_day(db, series)) else None)
                              for name, series in (("指数", "all"), ("两融", "margin_bal"), ("个股涨跌", "down5"), ("龙虎榜", "lhb_amt"), ("国债收益率", "cn2y"), ("ETF 份额", "etf_510300"))}
    if row is None:
        db.add(SentimentSnapshot(key="latest", payload_json=payload, updated_at=datetime.utcnow()))
    else:
        row.payload_json, row.updated_at = payload, datetime.utcnow()
    db.commit()
    days = [d.date().isoformat() for d in panel.index[-signals.COOLDOWN - 5:]]
    created = record_events(db, payload, days, live_since, settings)
    live = live_record(db, panel)
    db.merge(SentimentSnapshot(key="record", payload_json={"events": live}, updated_at=datetime.utcnow()))
    db.commit()
    created += weekly.record(db, panel, payload, live, near.nearness(panel), today, settings)
    sent = subscriptions.deliver_pending(db, settings)
    try:
        stats.send_report(db, settings, today)
    except Exception as exc:  # 给站长的统计信发不出去，不影响数据和订阅者
        logger.warning("sentiment owner report failed: %s", type(exc).__name__)
    return {"as_of": payload["as_of"], "failed_sources": failed, "events": created, **sent}


if __name__ == "__main__":
    from app.db.session import SessionLocal

    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with SessionLocal() as session:
        result = run(session, get_settings())
    logger.info("sentiment update: %s", result)
    sys.exit(PARTIAL if result["failed_sources"] else 0)
