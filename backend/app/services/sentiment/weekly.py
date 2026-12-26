"""周报：周末生成一次，写给选择收周报的订阅者。只说发生了什么，不给建议。"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import SentimentEvent, SentimentSnapshot
from app.services.sentiment import signals
from app.services.sentiment.subscriptions import WEEKLY as KIND

CLOSE = 80  # 2019 年以来 80% 的日子都离得更远，才值得一提


def _moved(now: float, then: float) -> str:
    change = round(100 * (now / then - 1), 1)
    return "几乎没动" if change == 0 else f"{'涨' if change > 0 else '跌'} {abs(change)}%"


def _than(now: float, then: float, when: str = "上周") -> str:
    change = round(100 * (now / then - 1), 1)
    return f"和{when}差不多" if abs(change) < 0.5 else f"比{when}{'多' if change > 0 else '少'} {abs(change)}%"


def compose(P: pd.DataFrame, payload: dict, live: list[dict], near: dict[str, int | None], monday: date, url: str) -> tuple[str, str] | None:
    """返回标题和正文；这周没有交易日时返回 None。"""
    start = pd.Timestamp(monday)
    week, before = P[P.index >= start], P[P.index < start]
    if week.empty or before.empty:
        return None
    market = _moved(week["all"].iloc[-1], before["all"].iloc[-1])
    in_week = lambda day: day is not None and day >= monday.isoformat()  # noqa: E731
    known = {s["id"]: s for s in payload["signals"] if s["kind"] != "trial"}  # 试用的不写进邮件
    named = lambda items: "、".join(f"「{s['name']}」" for s in items)  # noqa: E731
    # 单独提醒的几种，以真正公布过的为准，数据后来修订或暂时缺失都不改口
    sent = {e["signal"]: e["day"] for e in live if in_week(e["published"])}
    new = [known[i] for i in sent if i in known]
    first, last = week.index[0], week.index[-1]
    lines = [f"本周行情（{first.month} 月 {first.day} 日到 {last.month} 月 {last.day} 日）",
             f"大盘（中证全指）{market}，上证指数{_moved(week['sh'].iloc[-1], before['sh'].iloc[-1])}。"]
    heat, firm = payload["temperature"]["score"], payload["fragility"]["strength"]
    if heat is not None and firm is not None:
        lines.append(f"市场温度 {heat}，{signals.heat_name(heat)}；市场韧性 {firm}，{signals.strength_name(firm)}。两个数都从 0 到 100，温度越高越热，韧性越高越稳。")
    unsure = any(s["active"] is None for s in known.values())
    glowing = lambda s: bool(s["lit"]) and s["lit"][-1][1] == P.index[-1].date().isoformat()  # noqa: E731  和网页上的灯一致
    lanes = [s for s in known.values() if not s["mails"] and s["firings"] and in_week(s["firings"][-1]["day"])]
    days = [d.date().isoformat() for d in P.index[-signals.COOLDOWN - 5:]]
    lately = lambda s: max([f["day"] for f in s["firings"][-1:]] + [(s.get("again") or {}).get("last") or ""], default="")  # noqa: E731
    mailed = [s for s in known.values() if s["mails"] and glowing(s) and s not in new]
    told = {e["signal"] for e in live if e["day"] >= days[-signals.COOLDOWN:][0]}
    quiet = [s for s in mailed if in_week(lately(s))]  # 本周达到了条件，但没有单独发邮件
    for s in new:
        day = date.fromisoformat(sent[s["id"]])
        repeated = signals.repeat(s, day.isoformat(), days)
        lines.append(f"「{s['name']}」信号 {day.month} 月 {day.day} 日出现，{repeated}" if repeated else
                     f"「{s['name']}」信号出现。2019 年以来 {s['record']['n']} 次命中 {s['record']['hits']} 次，平时的概率是 {s['record']['base_pct']}%。")
    if not new and not lanes and not quiet:
        lines.append("有些数据还没到，暂时不能确定有没有新信号。" if unsure else "本周没有新信号。")
    if lanes:
        lines.append(f"{'另外，' if new else ''}{named(lanes)}本周刚出现。这类信号只写在周报里，不单独发邮件。")
    if again := [s for s in quiet if s["id"] in told]:
        lines.append(f"{named(again)}本周又出现了，近三个月已经提醒过，没有再发邮件。")
    if late := [s for s in quiet if s["id"] not in told]:
        lines.append(f"{named(late)}本周出现过，没有单独发邮件。")
    if still := [s for s in mailed if s not in quiet and s["id"] in told]:
        lines.append(f"{named(still)}最近一个月还出现过，近三个月已经提醒过，不再重复提醒。")
    older = [s for s in known.values() if glowing(s) and s not in [*new, *lanes, *quiet, *still]]
    if older:
        lines.append(f"最近一个月还出现过{named(older)}。")
    # 满三个月的一律写，准不准都写
    # 修订后日期会挪几天，算同一次；只看一天的信号不会挪，两个月内的两天各算各的
    apart = lambda i: 1 if "again" in known[i] else 60  # noqa: E731
    lit = lambda i, day: any(e["signal"] == i and abs(date.fromisoformat(e["day"]) - date.fromisoformat(day)).days < apart(i) for e in live)  # noqa: E731
    done = [(e["signal"], e) for e in live] + [(i, f) for i, s in known.items() for f in s["firings"] if not lit(i, f["day"])]
    for i, f in sorted(done, key=lambda pair: pair[1]["day"]):
        if i not in known or f["hit"] is None or not in_week(f["end"]):
            continue
        day, down = date.fromisoformat(f["day"]), known[i]["leans"] == "down"
        first_leg = f"先{'涨' if down else '跌'} {f['early']}%，再" if f["early"] else ""
        lines.append(f"{day.month} 月 {day.day} 日的「{known[i]['name']}」满三个月了：大盘{first_leg}"
                     f"从{'高点回撤' if down else '低点反弹'} {f['swing']}%，{'命中' if f['hit'] else '不到 10%，落空'}。")
    waiting = [(near[s["id"]], s["name"]) for s in known.values() if s["mails"] and s["active"] is False and not glowing(s) and s not in new and near.get(s["id"]) is not None]
    if waiting and max(waiting)[0] >= CLOSE:
        lines.append(f"「{max(waiting)[1]}」离触发条件已经不远，2019 年以来只有 {100 - max(waiting)[0]}% 的日子比现在更近。离得近不代表一定会出现。")
    turnover = week["amt_all"].mean()
    previous = before[before.index >= start - timedelta(days=7)]["amt_all"].mean()
    if pd.notna(turnover):
        lines.append(f"日均成交 {turnover / 1e4:.2f} 万亿元" + (f"，{_than(turnover, previous)}。" if pd.notna(previous) else "。"))
    margin, margin_before = week["margin_bal"].dropna(), before["margin_bal"].dropna()
    if len(margin) and len(margin_before):
        when = "上周" if margin_before.index[-1] >= start - timedelta(days=7) else "节前"
        lines.append(f"融资余额 {margin.iloc[-1] / 1e4:.2f} 万亿元，{_than(margin.iloc[-1], margin_before.iloc[-1], when)}。")
    news = f"{named(new)}信号出现" if new else "数据还没到齐" if unsure else f"{len(lanes) + len(quiet)} 个信号刚出现" if lanes or quiet else "没有新信号"
    return f"[A股情绪] 本周大盘{market}，{news}", "\n".join([*lines, "", f"查看数据：{url}/sentiment"])


def record(db: Session, P: pd.DataFrame, payload: dict, live: list[dict], near: dict[str, int | None], today: date, settings: Settings) -> int:
    """周末每周记一条。周六数据没取全就等下一次运行，周日照发。"""
    short = payload["failed_sources"] or any(s["active"] is None for s in payload["signals"] if s["kind"] != "trial")
    if today.weekday() < 5 or (today.weekday() == 5 and short):
        return 0
    monday = today - timedelta(days=today.weekday())
    done = db.get(SentimentSnapshot, KIND)
    if done and done.payload_json["week"] >= monday.isoformat():
        return 0
    letter = compose(P, payload, live, near, monday, settings.sentiment_public_url)
    if letter:
        db.add(SentimentEvent(signal_id=KIND, day=P.index[-1].date(), subject=letter[0][:200], body=letter[1]))
    db.merge(SentimentSnapshot(key=KIND, payload_json={"week": monday.isoformat()}))
    db.commit()
    return int(letter is not None)
