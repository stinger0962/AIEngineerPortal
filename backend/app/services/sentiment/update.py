"""更新任务：抓取 → 入库 → 计算 → 记录新触发的信号 → 发信。

运行：python -m app.services.sentiment.update
任一数据源失败不会中断其他数据源；页面会显示各数据的最新日期。
"""
from __future__ import annotations

import csv
import gzip
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.entities import SentimentEvent, SentimentPoint, SentimentSnapshot
from app.services.sentiment import signals, sources, subscriptions

logger = logging.getLogger(__name__)
CST = timezone(timedelta(hours=8))
OVERLAP = timedelta(days=15)  # 每次重取最近几天，吸收数据源的事后修订
ETF_DAYS_PER_RUN = 40
ETF_SEED = Path(__file__).with_name("etf_seed.csv.gz")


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


def refresh(db: Session, today: date) -> list[str]:
    """返回抓取失败的数据源名称。"""
    failed: list[str] = []

    def attempt(name: str, job) -> None:
        try:
            upsert(db, job())
        except Exception as exc:
            db.rollback()
            logger.warning("sentiment source %s failed: %s", name, type(exc).__name__)
            failed.append(name)

    load_etf_seed(db)
    with sources.client() as http:
        for code, name in sources.INDEXES.items():
            attempt(f"index:{code}", lambda c=code, n=name: sources.fetch_index(http, c, _since(db, n), today))
        attempt("margin", lambda: sources.fetch_margin(http, min(_since(db, "margin_bal"), _since(db, "guarantee_ratio"))))
        attempt("yield", lambda: sources.fetch_yield(http, _since(db, "cn10y")))
        last = last_day(db, "etf_510300")
        query = select(SentimentPoint.day).where(SentimentPoint.series == "sh").order_by(SentimentPoint.day)
        missing = db.scalars(query.where(SentimentPoint.day > last) if last else query.where(
            SentimentPoint.day >= today - timedelta(days=60))).all()
        # 必须按日期顺序补，遇到失败即停，否则会在中间留下永久缺口
        for day in missing[:ETF_DAYS_PER_RUN]:
            attempt("etf", lambda d=day: sources.fetch_etf_shares(http, d))
            if "etf" in failed:
                break
    return failed


def load_panel(db: Session) -> pd.DataFrame:
    rows = db.execute(select(SentimentPoint.series, SentimentPoint.day, SentimentPoint.value)).all()
    return signals.build_panel(pd.DataFrame(rows, columns=["series", "day", "value"]))


def email_body(signal: dict, day: str, url: str) -> str:
    record = signal["record"]
    label = "通过样本外检验的状态信号" if signal["tier"] == "validated" else "观察信号（未通过严格检验）"
    lines = [f"{signal['name']}（{day}）", "", signal["summary"], "", f"类别：{label}",
             f"历史首次触发 {record['n']} 次，其中 {record['hits']} 次，{signal['outcome']}；平时概率约 {record['base_pct']}%。"]
    if "state_record" in signal:
        s = signal["state_record"]
        lines.append(f"{s['since']} 年以来，处于该状态的交易日中有 {s['active_pct']}% {signal['outcome']}，平时为 {s['base_pct']}%。")
    return "\n".join([*lines, "", f"查看数据：{url}/sentiment"])


def record_events(db: Session, payload: dict, days: list[str], live_since: str, settings: Settings) -> int:
    """只记录上线后、且发生在最近三个交易日内的首次触发。"""
    created = 0
    for signal in payload["signals"]:
        if not signal["firings"]:
            continue
        day = signal["firings"][-1]["day"]
        if day not in days[-3:] or day <= live_since:
            continue
        # 数据修订可能让触发日前后挪动一两天，冷却期内视为同一次
        window_start = date.fromisoformat(days[max(0, len(days) - signals.COOLDOWN)])
        if db.scalar(select(SentimentEvent.id).where(SentimentEvent.signal_id == signal["id"], SentimentEvent.day >= window_start).limit(1)):
            continue
        db.add(SentimentEvent(signal_id=signal["id"], day=date.fromisoformat(day),
                              subject=f"[A股情绪] {signal['name']}", body=email_body(signal, day, settings.sentiment_public_url)))
        created += 1
    db.commit()
    return created


def run(db: Session, settings: Settings, today: date | None = None) -> dict:
    today = today or datetime.now(CST).date()
    failed = refresh(db, today)
    panel = load_panel(db)
    payload = signals.snapshot(panel)
    row = db.get(SentimentSnapshot, "latest")
    live_since = row.payload_json["live_since"] if row else payload["as_of"]
    payload["live_since"] = live_since
    payload["failed_sources"] = failed
    payload["source_days"] = {name: (d.isoformat() if (d := last_day(db, series)) else None)
                              for name, series in (("指数", "all"), ("两融", "margin_bal"), ("ETF 份额", "etf_510300"))}
    if row is None:
        db.add(SentimentSnapshot(key="latest", payload_json=payload, updated_at=datetime.utcnow()))
    else:
        row.payload_json, row.updated_at = payload, datetime.utcnow()
    db.commit()
    days = [d.date().isoformat() for d in panel.index[-signals.COOLDOWN - 5:]]
    created = record_events(db, payload, days, live_since, settings)
    return {"as_of": payload["as_of"], "failed": failed, "events": created, **subscriptions.deliver_pending(db, settings)}


if __name__ == "__main__":
    from app.db.session import SessionLocal

    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with SessionLocal() as session:
        logger.info("sentiment update: %s", run(session, get_settings()))
