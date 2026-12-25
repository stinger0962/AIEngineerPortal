"use client";

import Link from "next/link";
import { useState } from "react";

import type { Firing, Signal, Snapshot } from "@/lib/sentiment/api";
import type { Season } from "@/lib/sentiment/season";
import { Divider } from "./charm";
import { Page } from "./page";
import { told, Trend } from "./trend";
import styles from "./sentiment.module.css";

const date = (d: string) => `${d.slice(0, 4)} 年 ${Number(d.slice(5, 7))} 月 ${Number(d.slice(8))} 日`;

/** live：上线后当时就单独提醒过；past：上线前，按规则回头算出来的；silent：上线后出现过，但当时没有单独提醒。 */
type Entry = Firing & { signal: Signal; kind: "live" | "past" | "silent" };
const KINDS = {
  live: "上线后出现的，当时就发邮件提醒了。",
  past: "这是网站上线以前的事，按现在的规则回头算出来的，当时没有人收到提醒。",
  silent: "上线后出现的，但当时没有单独提醒，所以不算进上线后的成绩。",
};

const near = (a: string, b: string) => Math.abs(Date.parse(a) - Date.parse(b)) < 60 * 86_400_000;

export function entries(data: Snapshot): Entry[] {
  const { signals } = data;
  const live = (data.live ?? []).flatMap((e): Entry[] => {
    const signal = signals.find((s) => s.id === e.signal);
    return signal ? [{ ...e, signal, kind: "live" }] : [];
  });
  // 数据修订会让回头算的日期挪几天，和公布过的那次相差不到两个月就是同一次
  const same = (s: Signal, day: string) => live.some((e) => e.signal === s && near(e.day, day));
  const since = data.live_since ?? data.as_of;
  const rest = signals.flatMap((signal) => signal.firings.filter((f) => f.day >= "2019-01-01" && !same(signal, f.day))
    .map((f): Entry => ({ ...f, signal, kind: f.day <= since ? "past" : "silent" })));
  return [...live, ...rest].sort((a, b) => b.day.localeCompare(a.day));
}

const verdict = (e: Entry) => (e.hit === null ? "等结果" : e.hit ? "应验了" : "没应验");
const ink = (e: Entry) => (e.signal.leans === "down" ? styles.peakInk : styles.troughInk);

function List({ items }: { items: Entry[] }) {
  return (
    <ol className={styles.log}>
      {items.map((e) => (
        <li key={`${e.signal.id}${e.day}`}>
          <Link prefetch={false} href={`/sentiment/record/${e.signal.id}-${e.day}`}>
            <span>{date(e.day)}</span><b className={ink(e)}>{e.signal.name}</b>
            <span>{told(e, e.signal.leans)}</span>
            <b className={e.hit ? ink(e) : styles.wait}>{verdict(e)}</b>
          </Link>
        </li>
      ))}
    </ol>
  );
}

function Ledger({ data, season }: { data: Snapshot; season: Season }) {
  const all = entries(data);
  const live = all.filter((e) => e.kind === "live"), past = all.filter((e) => e.kind === "past"), silent = all.filter((e) => e.kind === "silent");
  const settled = live.filter((e) => e.hit !== null), known = past.filter((e) => e.hit !== null);
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}><p><Link href="/sentiment">回到 A 股情绪</Link></p></header>
        <h1>成绩单</h1>
        <div className={styles.intro}>
          <p>每一次信号出现、之后三个月大盘怎么走，都记在这里。没应验的也留着，不会删。</p>
          {data.live_since && <p>网站从 {date(data.live_since)}开始记录。{live.length ? `到现在单独提醒过 ${live.length} 次，${settled.length ? `${settled.length} 次有了结果，${settled.filter((e) => e.hit).length} 次应验了。` : "都还没满三个月。"}` : "到现在还没有单独提醒过。"}</p>}
        </div>
      </div>
      <Divider term={season.name} />
      <section aria-labelledby="live-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="live-title">上线以后</h2>
          <p>这些是当时就发邮件提醒的，最能说明准不准。</p>
        </div>
        {live.length ? <List items={live} /> : <p>还没有。第一次出现后会自动记到这里，满三个月写上结果。</p>}
        {silent.length > 0 && (
          <div className={styles.about}>
            <h3>也出现过，但没有单独提醒</h3>
            <p>多数是只写进每周小结的那几种，也有的是数据来晚了。列在这里，不算进上面的成绩。</p>
          </div>
        )}
        {silent.length > 0 && <List items={silent} />}
      </section>
      <Divider term={season.name} />
      <section aria-labelledby="past-title" className={`${styles.band} ${styles.tint}`}>
        <div className={styles.lead}>
          <h2 id="past-title">上线以前，回头算的</h2>
          <p>用现在的规则去算 2019 年以来的行情，{known.length} 次有结果，{known.filter((e) => e.hit).length} 次应验（不看信号、随便挑一天，见顶是 {data.signals.find((s) => s.leans === "down")?.record.base_pct}%，见底是 {data.signals.find((s) => s.leans === "up")?.record.base_pct}%）。规则是从很多种里挑出来的，所以这里会比以后的真实成绩好看一些。</p>
        </div>
        <List items={past} />
      </section>
    </>
  );
}

function Share({ title }: { title: string }) {
  const [done, setDone] = useState(false);
  async function share() {
    const url = window.location.href.split("?")[0];
    try {
      if (navigator.share) await navigator.share({ title, url });
      else { await navigator.clipboard.writeText(url); setDone(true); }
    } catch { /* 用户取消了分享 */ }
  }
  return <button className={styles.button} onClick={share}>{done ? "链接已复制" : "分享这一页"}</button>;
}

function Detail({ data, season, id }: { data: Snapshot; season: Season; id: string }) {
  const all = entries(data);
  // 数据修订后日期会挪几天，旧链接要能找到公布过的那次
  const e = all.find((x) => `${x.signal.id}-${x.day}` === id)
    ?? all.find((x) => id.startsWith(`${x.signal.id}-`) && near(x.day, id.slice(-10)));
  if (!e) return (
    <div className={`${styles.sky} ${styles.waiting}`}>
      <h1>没有这条记录</h1>
      <p>可能是数据修订后日期变了。</p>
      <Link href="/sentiment/record">看全部记录</Link>
    </div>
  );
  const s = e.signal, h = data.history, down = s.leans === "down";
  const at = h.day.indexOf(e.day), from = Math.max(0, at - 90), to = at + 100;
  const result = e.hit === null ? "还没满三个月，等结果" : `大盘${told(e, s.leans)}，${verdict(e)}`;
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}><p><Link href="/sentiment/record">全部记录</Link></p><p><Link href="/sentiment">回到首页</Link></p></header>
        <h1>「{s.name}」出现了</h1>
        <div className={styles.intro}>
          <p><b>{date(e.day)}</b>。{KINDS[e.kind]}</p>
          <p><b>{result}</b>。三个月内{down ? "从高点回撤" : "从低点反弹"} 10% 以上，算应验。</p>
          {e.net !== null && e.swing !== null && <p>{down ? "跌" : "涨"}到头的时候，大盘比出现第二天{(e.net > 0) === down ? "低" : "高"} {Math.abs(e.net)}%。</p>}
          <Share title={`「${s.name}」${date(e.day)}：${result}`} />
        </div>
      </div>
      <Divider term={season.name} />
      <section className={styles.band}>
        {at >= 0 && <div className={styles.lead}>
          <h2>{e.hit === null ? "出现以后到现在" : "出现以后的三个月"}</h2>
          <p>灰线是大盘（中证全指），圆点是出现的那天，加粗的是之后三个月。</p>
        </div>}
        {at >= 0 && <Trend day={h.day.slice(from, to)} values={h.all.slice(from, to)} label="大盘" format={(v) => v.toFixed(0)} marks={[{ ...e, leans: s.leans }]} height={320} />}
        <div className={styles.about}>
          <h3>什么是「{s.name}」</h3>
          <p>{s.plain}</p>
          <p>2019 年以来出现过 {s.record.n} 次（不算还没满三个月的），应验 {s.record.hits} 次。不看信号、随便挑一天，应验的是 {s.record.base_pct}%。次数不多，只能当参考，不是投资建议。</p>
        </div>
      </section>
    </>
  );
}

export function RecordList({ season }: { season: Season }) {
  return <Page>{(data) => <Ledger data={data} season={season} />}</Page>;
}

export function RecordEntry({ season, id }: { season: Season; id: string }) {
  return <Page>{(data) => <Detail data={data} season={season} id={id} />}</Page>;
}
