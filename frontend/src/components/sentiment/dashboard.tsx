"use client";

import Link from "next/link";
import { useState } from "react";

import { remember, useMembership } from "@/lib/sentiment/membership";
import { subscribe, type Reading, type Signal, type Snapshot } from "@/lib/sentiment/api";
import type { Season } from "@/lib/sentiment/season";
import { charmCall, Divider, Hanging } from "./charm";
import { Page } from "./page";
import { month, moved, Trend, type Mark } from "./trend";
import styles from "./sentiment.module.css";

const SINCE = "2019-01-01"; // 计分起点
const DIGITS = "零一二三四五六七八九十";
const zh = (n: number) => (n === 2 ? "两" : DIGITS[n] ?? String(n));
const recent = (s: Signal): Mark[] => s.firings.filter((f) => f.day >= SINCE).map((f) => ({ ...f, up: f.hit === (s.leans === "up") }));

function headline(mailing: Signal[]): string {
  const on = mailing.filter((s) => s.active);
  if (!mailing.length) return "目前没有够准的苗头";
  if (on.length === 1) return `「${on[0].name}」出现了`;
  if (on.length) return `${zh(on.length)}种苗头同时出现了`;
  if (mailing.some((s) => s.active === null)) return "有些数据还没到，今天先等等";
  return "今天没有新苗头";
}

function Lamps({ signals, term, onPick }: { signals: Signal[]; term: string; onPick: (id: string) => void }) {
  const groups = [
    { title: "过去出现后，大盘跌的时候多一些", items: signals.filter((s) => s.leans === "down") },
    { title: "过去出现后，大盘涨的时候多一些", items: signals.filter((s) => s.leans === "up") },
  ].filter((g) => g.items.length);
  return (
    <div className={styles.lamps}>
      {groups.map((g) => (
        <section key={g.title} style={{ "--count": g.items.length } as React.CSSProperties}>
          <h2>{g.title}</h2>
          <ul>
            {g.items.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`} onClick={() => onPick(s.id)}>
                  <Hanging term={term} lit={s.active === true} />
                  <b>{s.name}</b>
                  <span>{s.active === null ? "等数据" : s.active ? "出现了" : "今天没出现"}</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Arrow({ f }: { f: Mark }) {
  if (f.outcome === null) return <i className={styles.wait} title={`${month(f.day)}：还没满三个月`}>?</i>;
  return <i className={f.up ? styles.rise : styles.fall} title={`${month(f.day)}：之后三个月${moved(f.outcome)}`}>{f.up ? "▲" : "▼"}</i>;
}

function Row({ signal: s, history, open, onToggle }: { signal: Signal; history: Snapshot["history"]; open: boolean; onToggle: () => void }) {
  const events = recent(s), { n, hits, base_pct } = s.record;
  const settled = events.flatMap((f) => (f.outcome === null ? [] : [f.outcome]));
  const mean = settled.reduce((a, b) => a + b, 0) / (settled.length || 1);
  const market = s.index === "sh" ? "上证指数" : "全部 A 股（中证全指）";
  const pending = events.find((f) => f.outcome === null);
  return (
    <article id={s.id} className={styles.row}>
      <div className={styles.what}>
        <h3>{s.name}{s.active && <mark>出现了</mark>}</h3>
        {s.plain && <p>{s.plain}</p>}
      </div>
      <div className={styles.past}>
        <p>出现过 {n} 次，<b>之后 {hits} 次大盘{s.outcome}</b></p>
        <p className={styles.arrows} aria-hidden="true">{events.map((f) => <Arrow key={f.day} f={f} />)}</p>
        {pending && <p className={styles.soft}>{month(pending.day)}那次还没满三个月，结果未知</p>}
        {s.hindsight && <p className={styles.soft}>这条是看过历史后才定的，分数可能偏高</p>}
      </div>
      <p className={styles.points}>{s.score === null ? "暂无评分" : <><strong>{s.score}</strong>分</>}</p>
      <button className={styles.more} aria-expanded={open} aria-controls={open ? `${s.id}-more` : undefined} aria-label={`${open ? "收起" : "看看过去几次"}：${s.name}`} onClick={onToggle}>{open ? "收起" : "看看过去几次"}</button>
      {open && (
        <div id={`${s.id}-more`} className={styles.story}>
          <p>
            灰线是{market}。圆点是「{s.name}」出现的那天，之后三个月的走势加粗：最后涨了是<b className={styles.rise}>红线</b>，跌了是<b className={styles.fall}>绿线</b>。
            {settled.length > 0 && <>这 {n} 次平均{moved(Number(mean.toFixed(1)))}{(mean > 0) !== (s.leans === "up") && `，因为${s.leans === "up" ? "跌的那几次跌得更多" : "涨的那几次涨得更多"}`}。</>}
            {base_pct !== null && <>作个对比：平时随便挑一天，三个月后大盘{s.leans === "up" ? "上涨" : "下跌"}的可能性是 {base_pct}%。</>}
          </p>
          <Trend day={history.day} values={s.index === "sh" ? history.sh : history.all} label={market} format={(v) => v.toFixed(0)} marks={events} height={300} />
          <ol className={styles.times}>
            {[...events].reverse().map((f) => (
              <li key={f.day}><Link prefetch={false} href={`/sentiment/record/${s.id}-${f.day}`}>{month(f.day)}</Link><b className={f.outcome === null ? styles.wait : f.up ? styles.rise : styles.fall}>{f.outcome === null ? "等结果" : moved(f.outcome)}</b></li>
            ))}
          </ol>
          {s.rule && <details><summary>想看具体怎么算</summary><p>{s.rule}</p></details>}
        </div>
      )}
    </article>
  );
}

const level = (p: number) => (p < 20 ? 0 : p < 40 ? 1 : p <= 60 ? 2 : p <= 80 ? 3 : 4);
type Ask = { ask: string; ends: [string, string]; words: string[]; fact: (v: number) => string };
const ASKS: Record<string, Ask> = {
  turnover: { ask: "市场热闹吗？", ends: ["冷清", "热闹"], words: ["很冷清", "有点冷清", "一般", "比较热闹", "非常热闹"], fact: (v) => `最近每天大约成交 ${(v / 1e4).toFixed(2)} 万亿元` },
  small_share: { ask: "大家爱炒小公司吗？", ends: ["不爱", "很爱"], words: ["很少炒", "不太爱炒", "一般", "比较爱炒", "炒得很凶"], fact: (v) => `每成交 100 元，约 ${v.toFixed(0)} 元买卖的是小公司（中证 1000）` },
  margin_share: { ask: "借钱炒股的人活跃吗？", ends: ["安静", "活跃"], words: ["很安静", "不太活跃", "一般", "比较活跃", "非常活跃"], fact: (v) => `每成交 100 元，约 ${v.toFixed(0)} 元是融资融券（借钱买股，或借股票来卖）` },
  guarantee: { ask: "借钱的人手头紧吗？", ends: ["紧", "松"], words: ["比平时紧很多", "比平时紧一点", "和平时差不多", "比平时松一点", "比平时松很多"], fact: (v) => `平均每欠 100 元，账户里有 ${v.toFixed(0)} 元资产，通常低于 130 元才会被强制卖出` },
  erp: { ask: "和国债比，股票便宜吗？", ends: ["贵", "便宜"], words: ["很贵", "偏贵", "一般", "偏便宜", "很便宜"], fact: (v) => `花 100 元买股票，对应的公司一年利润比十年期国债的利息${v >= 0 ? "多" : "少"} ${Math.abs(v)} 元` },
};
const PARTS: Record<string, { ask: string; ends: [string, string] }> = {
  downside: { ask: "最近跌得急吗？", ends: ["不急", "很急"] },
  trend: { ask: "比半年均价低很多吗？", ends: ["不多", "很多"] },
  breadth: { ask: "跌破半年均价的行业多吗？", ends: ["不多", "很多"] },
  illiquidity: { ask: "小公司股票难卖吗？", ends: ["不难", "很难"] },
};

function Scale({ value, ends }: { value: number | null; ends: [string, string] }) {
  return (
    <span className={styles.scale} aria-hidden="true">
      <span>{ends[0]}</span><span className={styles.track}>{value !== null && <i style={{ left: `${value}%` }} />}</span><span>{ends[1]}</span>
    </span>
  );
}

function Answer({ r }: { r: Reading }) {
  const a = ASKS[r.id];
  if (!a) return null;
  return (
    <div className={styles.answer}>
      <dt>{a.ask}</dt>
      <dd>
        <b>{r.percentile === null ? "暂无数据" : a.words[level(r.percentile)]}</b>
        <Scale value={r.percentile} ends={a.ends} />
        {r.value !== null && <span className={styles.soft}>{a.fact(r.value)}</span>}
      </dd>
    </div>
  );
}

const latest = (values: (number | null)[]) => values.filter((v) => v !== null).at(-1);

/** 最近一个月和一年来的变化，各半句。 */
function change(values: (number | null)[]): string {
  const now = latest(values);
  const since = (days: number, when: string) => {
    const then = latest(values.slice(0, -days));
    if (!now || !then) return [];
    const c = Math.round(100 * (now / then - 1));
    return [c === 0 ? `和${when}差不多` : `比${when}${c > 0 ? "多" : "少"} ${Math.abs(c)}%`];
  };
  return [...since(21, "一个月前"), ...since(243, "一年前")].join("，");
}

function Money({ day, values, title, note, format }: { day: string[]; values: (number | null)[]; title: string; note: string; format: (v: number) => string }) {
  const now = latest(values);
  return (
    <div className={styles.money}>
      <h3>{title}</h3>
      <p><strong>{now ? format(now) : "暂无"}</strong> {change(values)}</p>
      <p className={styles.soft}>{note}</p>
      <Trend day={day} values={values} label={title} format={format} />
    </div>
  );
}

function Subscribe() {
  const [email, setEmail] = useState("");
  const [weekly, setWeekly] = useState(true);
  const [busy, setBusy] = useState(false);
  const membership = useMembership();
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await subscribe(email, weekly);
      remember("pending");
    } catch (err) {
      setError(err instanceof Error ? err.message : "请求失败，请稍后再试");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="subscribe" className={styles.subscribe} aria-labelledby="subscribe-title">
      <div>
        <h2 id="subscribe-title">{membership === "active" ? "你已经订阅了" : membership === "pending" ? "还差一步，去邮箱确认" : "有新苗头，就发邮件告诉你"}</h2>
        <p>同一种苗头，三个月内只提醒一次。{membership === "none" && "不要小结的话，没有新苗头就不打扰你。"}</p>
        <p>邮箱只用来发这些提醒，不会给别人。每封邮件里都能退订。</p>
      </div>
      <div>
        {membership === "active" ? (
          <div role="status" className={styles.joined}>
            <p>有新苗头出现时，会发到你的邮箱。想退订，点邮件底部的“退订”。</p>
            <button className={styles.plain} onClick={() => remember("none")}>换邮箱或改选项</button>
          </div>
        ) : membership === "pending" ? (
          <div role="status" className={styles.joined}>
            <p>请到邮箱里点“确认订阅”。没收到的话，看看垃圾邮件。已经订阅过、选项也没变的邮箱，不会再收到确认信。</p>
            <button className={styles.button} onClick={() => remember("active")}>我已经确认了</button>
            <button className={styles.plain} onClick={() => remember("none")}>换个邮箱</button>
          </div>
        ) : (
          <form onSubmit={submit}>
            <label htmlFor="email">邮箱</label>
            <input id="email" type="email" required maxLength={254} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className={styles.button} disabled={busy}>订阅</button>
            <label className={styles.check}><input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} />也要每周小结（周末一封）</label>
            <button type="button" className={styles.plain} onClick={() => remember("active")}>我已经订阅过了</button>
          </form>
        )}
        <p role="alert" className={styles.error}>{error}</p>
      </div>
    </section>
  );
}

function Content({ data, season }: { data: Snapshot; season: Season }) {
  const { fragility: f, history: h } = data;
  const membership = useMembership();
  const mailing = data.signals.filter((s) => s.mails);
  const paused = data.signals.filter((s) => !s.mails && s.id !== "fragility");
  const shown = [...mailing, ...paused];
  const counts = shown.map((s) => s.record.n);
  const [open, setOpen] = useState<string | null>(shown[0]?.id ?? null);
  const state = data.signals.find((s) => s.id === "fragility")?.state_record;
  const stale = (Date.now() - Date.parse(data.as_of)) / 86_400_000 > 12;
  const on = mailing.filter((s) => s.active);
  const waiting = mailing.flatMap((s) => (s.active !== false ? [] : recent(s).filter((x) => x.outcome === null).map((x) => ({ s, x }))));
  const fragile = f.score === null ? null : f.score >= f.threshold ? "比较脆弱" : f.score >= 50 ? "有一点脆弱" : "还算结实";
  const [, m, d] = data.as_of.split("-").map(Number);
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}>
          <p><b>A 股情绪</b></p>
          <p className={styles.term}>节气 <b>{season.name}</b></p>
          <p>数据到 {m} 月 {d} 日收盘</p>
        </header>
        {stale && <p role="status" className={styles.stale}>数据已经超过 12 天没有更新，下面的内容可能过时了。</p>}
        <h1>{headline(mailing)}</h1>
        <div className={styles.intro}>
          <p>
            有些情况出现以后，大盘接下来三个月涨或跌的时候会比平时多。{mailing.length > 0 ? <>我们找出了{zh(mailing.length)}种这样的苗头，每天收盘后替你看一遍。哪种出现了，哪{charmCall(season.name)}就亮。</> : "我们一直在盯着几种，只是最近的结果都不够准，所以暂时不提醒。"}
          </p>
          {on.map((s) => <p key={s.id}><b>{s.name}</b>：过去出现过 {s.record.n} 次，三个月后再看，{s.record.hits} 次大盘{s.outcome}。</p>)}
          {fragile && f.score !== null && f.score >= f.threshold && (
            <p>{on.length ? "另外" : "不过"}，<b>市场眼下比较脆弱</b>。过去这种时候，出现大跌的情况比平时多。<a href="#fragile">看看怎么回事</a></p>
          )}
          {waiting.map(({ s, x }) => <p key={s.id}>{Number(x.day.slice(5, 7))} 月出现过「{s.name}」，现在已经不亮了。三个月还没到，准不准要再等等。</p>)}
          {data.subscribe_enabled && (membership === "active"
            ? <p>你已经订阅了，出现时会发邮件告诉你。</p>
            : <a href="#subscribe" className={styles.button}>{membership === "pending" ? "还差一步，去邮箱确认" : "出现时发邮件告诉我"}</a>)}
        </div>
        <Lamps signals={mailing} term={season.name} onPick={setOpen} />
      </div>

      <Divider term={season.name} />
      <section aria-labelledby="record-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="record-title">这些苗头，过去准不准？</h2>
          <p>
            每个箭头是过去出现的一次：<b className={styles.rise}>▲</b> 三个月后大盘涨了，<b className={styles.fall}>▼</b> 三个月后跌了，从早到晚排列。
          </p>
          <p>
            右边是我们打的分。50 分表示和随便挑一天差不多；越准、次数越多，分数越高。因为次数都不多，分数打了折扣，也不等于涨跌的概率。
          </p>
        </div>
        {shown.map((s) => <Row key={s.id} signal={s} history={h} open={open === s.id} onToggle={() => setOpen(open === s.id ? null : s.id)} />)}
        <p className={styles.ledger}><Link href="/sentiment/record">看成绩单：每一次出现，后来怎样</Link></p>
        {paused.length > 0 && <p className={styles.soft}>不到 {data.mail_score} 分的，出现了也不会亮、不发邮件。</p>}
      </section>

      <Divider term={season.name} />
      <section aria-labelledby="temp-title" className={`${styles.band} ${styles.tint}`}>
        <div className={styles.lead}>
          <h2 id="temp-title">现在的市场是什么状态？</h2>
          <p>都是拿现在和过去三年比。</p>
        </div>
        <div className={styles.temps}>
          <dl>{data.readings.map((r) => <Answer key={r.id} r={r} />)}</dl>
          <div className={styles.fragile} id="fragile">
            <h3>现在的市场结实吗？</h3>
            <p><strong>{fragile ?? "暂无数据"}</strong></p>
            {state && f.score !== null && (
              <p>
过去市场{f.score >= f.threshold ? "像现在这么脆弱" : "很脆弱"}的时候，有 {state.active_pct}% 的情况，大盘在之后三个月里跌超过 8%。随便挑一天的话，是 {state.base_pct}%。
              </p>
            )}
            <dl>
              {f.parts.map((p) => {
                const q = PARTS[p.id];
                return q && (
                  <div key={p.id}>
                    <dt>{q.ask}</dt>
                    <dd>
                      {p.percentile === null ? "暂无数据" : <span className={styles.srOnly}>{q.ends[0]}到{q.ends[1]}之间，从 0 到 100 排在 {p.percentile}</span>}
                      <Scale value={p.percentile} ends={q.ends} />
                    </dd>
                  </div>
                );
              })}
            </dl>
          </div>
        </div>
      </section>

      <Divider term={season.name} />
      <section aria-labelledby="money-title" className={styles.band}>
        <div className={styles.lead}><h2 id="money-title">钱最近往哪边走？</h2></div>
        <div className={styles.trends}>
          <Money day={h.day} values={h.margin} title="借来炒股的钱" note="这是还没还的总额，也叫融资余额。上面说的“活跃”看的是每天买卖里的占比，两个不一定同步。" format={(v) => `${(v / 1e4).toFixed(2)} 万亿元`} />
          <Money day={h.day} values={h.etf} title="大资金常买的基金" note="只统计有代表性的三只 ETF（510300、510050、510500）的总份额。突然变多，常常是大资金在买。" format={(v) => `${v.toFixed(0)} 亿份`} />
        </div>
      </section>

      <Divider term={season.name} />
      <div className={styles.ground}>
        {data.subscribe_enabled && <Subscribe />}
        <footer className={styles.foot}>
          <h2>你可能还想问</h2>
          <dl>
            <div><dt>这能预测涨跌吗？</dt><dd>不能保证。每种苗头只出现过{counts.length > 0 && ` ${Math.min(...counts)} 到 ${Math.max(...counts)} `}次，看着准也可能只是碰巧。我们一共试过 19 种，上线时留下了 6 种；就算全靠蒙，也会有三四种看起来挺准。</dd></div>
            <div><dt>会告诉我该买还是该卖吗？</dt><dd>不会。这里只告诉你现在出现了什么，以及以前出现之后大盘是涨是跌。这不是投资建议。</dd></div>
            <div><dt>分数会变吗？</dt><dd>会。每次出现满三个月，就按结果重新打分。「三个月」指 60 个交易日，从出现的第二天收盘算起。</dd></div>
            <div><dt>会记录我什么吗？</dt><dd>只数每天有多少次访问、从哪个网站来，不用 cookie，也不记你是谁。网站用的 Cloudflare 也会统计访问量和打开速度，同样不用 cookie。订阅的话，会存下你的邮箱、选了哪些邮件、从哪个网站来，以及订阅和退订的时间。这个网页记得你订阅过，是因为你的浏览器自己记了一笔，里面没有邮箱。</dd></div>
            <div><dt>页面的颜色和图案为什么会变？</dt><dd>跟着二十四节气换，和行情没有关系。现在是{season.name}，{season.nextDay}换成{season.next}。</dd></div>
            <div><dt>数据从哪来？</dt><dd>中证指数、东方财富和上海证券交易所。各项更新到：{Object.entries(data.source_days).map(([k, v]) => `${k === "两融" ? "融资融券" : k} ${v ?? "暂无"}`).join("，")}。{data.failed_sources.length > 0 && "有些数据这次没取到，会自动再试。"}</dd></div>
          </dl>
        </footer>
      </div>
    </>
  );
}

export function SentimentDashboard({ season }: { season: Season }) {
  return <Page>{(data) => <Content data={data} season={season} />}</Page>;
}
