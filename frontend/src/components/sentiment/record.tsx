"use client";

import Link from "next/link";
import { useState } from "react";

import type { Firing, Signal, Snapshot } from "@/lib/sentiment/api";
import type { Season } from "@/lib/sentiment/season";
import { Appeared, Divider } from "./charm";
import { Page } from "./page";
import { date, Early, told, Trend } from "./trend";
import styles from "./sentiment.module.css";

/** live：上线后当时就单独提醒过；past：上线前，按规则回头算出来的；silent：上线后出现过，但当时没有单独提醒。 */
type Entry = Firing & { signal: Signal; kind: "live" | "past" | "silent" };
const KINDS = {
  live: "当时已发邮件提醒。",
  past: "这次发生在网站上线之前，是按现在的规则推算出来的。",
  silent: "这次发生在网站上线之后，当时没有单独发邮件。",
};
const TRIAL = { past: "这次发生在试用之前，是按现在的规则推算出来的。", silent: "这次发生在试用期间，没有发邮件。" };

const near = (a: string, b: string) => Math.abs(Date.parse(a) - Date.parse(b)) < 60 * 86_400_000;

function entries(data: Snapshot): Entry[] {
  const { signals } = data;
  const live = (data.live ?? []).flatMap((e): Entry[] => {
    const signal = signals.find((s) => s.id === e.signal);
    return signal ? [{ ...e, signal, kind: "live" }] : [];
  });
  // 数据修订会让回头算的日期挪几天，和公布过的那次相差不到两个月就是同一次；只看一天的信号不会挪
  const same = (s: Signal, day: string) => live.some((e) => e.signal === s && (s.again ? e.day === day : near(e.day, day)));
  const since = data.live_since ?? data.as_of;
  const rest = signals.flatMap((signal) => signal.firings.filter((f) => f.day >= "2019-01-01" && !same(signal, f.day))
    .map((f): Entry => ({ ...f, signal, kind: f.day <= (signal.trial?.since ?? since) ? "past" : "silent" })));
  return [...live, ...rest].sort((a, b) => b.day.localeCompare(a.day));
}

const verdict = (e: Entry) => (e.hit === null ? "待定" : e.hit ? "命中" : "落空");
function Share({ title }: { title: string }) {
  const [done, setDone] = useState(false);
  async function share() {
    const url = window.location.href.split("?")[0];
    try {
      if (navigator.share) await navigator.share({ title, url });
      else { await navigator.clipboard.writeText(url); setDone(true); }
    } catch { /* 用户取消了分享 */ }
  }
  return <button className={styles.button} onClick={share}>{done ? "链接已复制" : "分享"}</button>;
}

function Detail({ data, season, id }: { data: Snapshot; season: Season; id: string }) {
  const all = entries(data);
  // 数据修订后日期会挪几天，旧链接要能找到公布过的那次
  const e = all.find((x) => `${x.signal.id}-${x.day}` === id)
    ?? all.find((x) => id.startsWith(`${x.signal.id}-`) && near(x.day, id.slice(-10)));
  if (!e) return (
    <div className={`${styles.sky} ${styles.waiting}`}>
      <h1>没有这条记录</h1>
      <p>可能是数据修订后日期变了，也可能是这个信号已经撤下。</p>
      <Link href="/sentiment">返回首页</Link>
    </div>
  );
  const s = e.signal, h = data.history, down = s.leans === "down";
  const drawn = h.day.includes(e.day);
  const result = e.hit === null ? "还不满三个月，结果待定" : `大盘${told(e, s.leans)}，${verdict(e)}`;
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}><p><Link href={`/sentiment#${s.id}`}>返回首页</Link></p></header>
        <h1><Appeared name={s.name} /></h1>
        <div className={styles.intro}>
          <p><b>{date(e.day)}出现</b>，{down ? "见顶" : "见底"}信号{s.trial && "，试用中"}。{s.trial && e.kind !== "live" ? TRIAL[e.kind] : KINDS[e.kind]}</p>
          <p><b>{result}</b>。三个月内{down ? "从高点回撤" : "从低点反弹"} 10% 以上算命中。</p>
          {e.net !== null && e.swing !== null && <p>{down ? "跌到最低" : "涨到最高"}时，大盘比信号出现次日{(e.net > 0) === down ? "低" : "高"} {Math.abs(e.net)}%。</p>}
          <Share title={`${down ? "见顶" : "见底"}信号「${s.name}」${date(e.day)}：${result}`} />
        </div>
      </div>
      <Divider term={season.name} />
      <section className={styles.band}>
        {drawn && <div className={styles.lead}>
          <h2>{e.hit === null ? "信号出现至今" : "之后三个月的走势"}</h2>
          <p>大盘用的是中证全指。大圆点是信号出现当天，加粗部分是之后三个月{e.swing !== null && `，两个小点之间就是那段${down ? "回撤" : "反弹"}`}。</p>
        </div>}
        {drawn && <Trend day={h.day} all={h.all} firing={e} leans={s.leans} label="信号出现前后的大盘走势" height={340} />}
        <div className={styles.about}>
          <h3>「{s.name}」说明</h3>
          <p>{s.plain}</p>
          <Early s={s} />
          <p>2019 年以来有结果的 {s.record.n} 次里，命中 {s.record.hits} 次；平时的概率是 {s.record.base_pct}%。次数不多，仅供参考，不构成投资建议。</p>
        </div>
      </section>
    </>
  );
}

export function RecordEntry({ season, id }: { season: Season; id: string }) {
  return <Page short>{(data) => <Detail data={data} season={season} id={id} />}</Page>;
}
