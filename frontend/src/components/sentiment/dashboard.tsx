"use client";

import Link from "next/link";
import { useState } from "react";

import { remember, useMembership } from "@/lib/sentiment/membership";
import { subscribe, type Reading, type Signal, type Snapshot } from "@/lib/sentiment/api";
import type { Season } from "@/lib/sentiment/season";
import { charmCall, Divider, Hanging } from "./charm";
import { Page } from "./page";
import { Timeline, Together } from "./timeline";
import { Past, recent, Where } from "./past";
import { month, Trend } from "./trend";
import styles from "./sentiment.module.css";

const DIGITS = "零一二三四五六七八九十";
const zh = (n: number) => (n === 2 ? "两" : n > 10 && n < 20 ? `十${DIGITS[n - 10]}` : DIGITS[n] ?? String(n));
const rate = (s: Signal) => (s.record.n ? s.record.hits / s.record.n : -1);
const byRate = (a: Signal, b: Signal) => rate(b) - rate(a) || b.record.n - a.record.n;
const STRONG = 80;
/** 应验比例。只出现过几次的不算数，不参加高亮。 */
const percent = (t: { n: number; hits: number }) => (t.n ? Math.round((100 * t.hits) / t.n) : null);
const strong = (t: { n: number; hits: number }) => t.n >= 5 && (percent(t) ?? 0) >= STRONG;
const side = (leans: Signal["leans"]) => (leans === "down" ? styles.peakSide : styles.troughSide);
const swing = (s: Signal) => (s.leans === "down" ? "大回撤" : "大反弹");

function headline(mailing: Signal[], lit: Signal[]): string {
  const on = mailing.filter((s) => s.active);
  if (on.length === 1) return on[0].kind === "combo" ? "几种见顶信号一起亮了" : `「${on[0].name}」出现了`;
  if (on.length) return `${zh(on.length)}种要紧的信号同时出现了`;
  if (mailing.some((s) => s.active === null)) return "有些数据还没到，今天先等等";
  return lit.length ? `今天没有大动静，有${zh(lit.length)}种小苗头亮着` : "今天没有新苗头";
}

const isLit = (s: Signal, today: string) => s.lit.at(-1)?.[1] === today;

function Lamps({ signals, today, term, onPick }: { signals: Signal[]; today: string; term: string; onPick: (id: string) => void }) {
  const groups = [
    { leans: "down" as const, title: "见顶信号，亮了留意大回撤", items: signals.filter((s) => s.leans === "down") },
    { leans: "up" as const, title: "见底信号，亮了留意大反弹", items: signals.filter((s) => s.leans === "up") },
  ].filter((g) => g.items.length);
  return (
    <div className={styles.lamps}>
      {groups.map((g) => (
        <section key={g.title} className={side(g.leans)} style={{ "--count": g.items.length } as React.CSSProperties}>
          <h2>{g.title}</h2>
          <ul>
            {g.items.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`} onClick={() => onPick(s.id)}>
                  <Hanging term={term} lit={isLit(s, today)} />
                  <b>{s.name}</b>
                  <span>{isLit(s, today) ? "亮着" : s.active === null ? "等数据" : "没亮"}</span>
                  {strong(s.record) && <em>{percent(s.record)}% 应验</em>}
                </a>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Temper({ s }: { s: Signal }) {
  const t = s.temper;
  if (!t) return null;
  const way = s.leans === "down" ? "涨" : "跌", share = t.early5 / t.hits;
  return (
    <>
      它的脾气：{share >= 0.4 ? "倾向于过早。" : share >= 0.25 ? "有时会过早。" : "不太会过早。"}2006 年以来应验的 {t.hits} 次里，有 {t.early5} 次大盘先{way}了 5% 以上才掉头。
      一般是先{way} {t.early}%，第 {t.turn_day} 个交易日左右{s.leans === "down" ? "见顶" : "见底"}。不管应验没有，最难受的一次，三个月里最多{way}过 {t.worst}%。
    </>
  );
}

function Row({ signal: s, open, onToggle }: { signal: Signal; open: boolean; onToggle: () => void }) {
  const events = recent(s), { n, hits } = s.record;
  const pending = events.find((f) => f.hit === null);
  return (
    <article id={s.id} className={`${styles.row} ${side(s.leans)} ${strong(s.record) ? styles.strong : ""}`}>
      <div className={styles.what}>
        <h4>{s.name}{s.active && <mark>出现了</mark>}</h4>
        <p>{s.plain}</p>
      </div>
      <div className={styles.past}>
        <p>2019 年以来 {n} 次，<b>{hits} 次后来有{swing(s)}</b></p>
        {s.earlier.n > 0 && <p className={styles.soft}>2006 到 2018 年：{s.earlier.n} 次里 {s.earlier.hits} 次，{strong(s.earlier) ? <b>{percent(s.earlier)}%</b> : `${percent(s.earlier)}%`}</p>}
        {pending && <p className={styles.soft}>{month(pending.day)}那次还没满三个月</p>}
      </div>
      <p className={styles.points}><strong>{n ? `${percent(s.record)}%` : "暂无"}</strong></p>
      <button className={styles.more} aria-expanded={open} aria-controls={open ? `${s.id}-more` : undefined} aria-label={`${open ? "收起" : "看看过去几次"}：${s.name}`} onClick={onToggle}>{open ? "收起" : "看看过去几次"}</button>
      {open && (
        <div id={`${s.id}-more`} className={styles.story}>
          <p><Temper s={s} /></p>
          <Past signal={s} />
          <details><summary>想看具体怎么算</summary><p>{s.rule}</p></details>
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
        <h2 id="subscribe-title">{membership === "active" ? "你已经订阅了" : membership === "pending" ? "还差一步，去邮箱确认" : "要紧的信号出现，就发邮件告诉你"}</h2>
        <p>单独提醒的有三种：「高位撤离稳健股」「几种见顶信号一起亮」「突然恐慌」。同一种，三个月内只提醒一次。其余的写在每周小结里。</p>
        <p>邮箱只用来发这些提醒，不会给别人。每封邮件里都能退订。</p>
      </div>
      <div>
        {membership === "active" ? (
          <div role="status" className={styles.joined}>
            <p>要紧的信号出现时，会发到你的邮箱。想退订，点邮件底部的“退订”。</p>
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

function Content({ data: raw, season }: { data: Snapshot; season: Season }) {
  const data = { ...raw, signals: [...raw.signals].sort(byRate) };
  const { fragility: f, history: h } = data;
  const membership = useMembership();
  const mailing = data.signals.filter((s) => s.mails), lanes = data.signals.filter((s) => s.kind !== "combo");
  const combo = data.signals.find((s) => s.kind === "combo");
  const groups = [
    { leans: "down" as const, title: "见顶信号：出现以后，留意大回撤", items: data.signals.filter((s) => s.leans === "down") },
    { leans: "up" as const, title: "见底信号：出现以后，留意大反弹", items: data.signals.filter((s) => s.leans === "up") },
  ];
  const [open, setOpen] = useState<string | null>(data.signals[0]?.id ?? null);
  const state = f.record;
  const stale = (Date.now() - Date.parse(data.as_of)) / 86_400_000 > 12;
  const on = mailing.filter((s) => s.active), lit = lanes.filter((s) => isLit(s, data.as_of) && !on.includes(s));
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
        <h1>{headline(mailing, lit)}</h1>
        <div className={styles.intro}>
          <p>
            我们每天收盘后看{zh(lanes.length)}种信号。有的亮了以后，接下来三个月里大盘更容易有一次大回撤；有的亮了以后，更容易有一次大反弹。不一定马上来。哪种出现了，哪{charmCall(season.name)}就亮一个月。
          </p>
          {on.map((s) => <p key={s.id}><b>{s.name}</b>：2019 年以来出现过 {s.record.n} 次，{s.record.hits} 次后来有{swing(s)}。不看信号，随便挑一天是 {s.record.base_pct}%。</p>)}
          {lit.length > 0 && <p>最近一个月亮着的：{lit.map((s) => `「${s.name}」（留意${swing(s)}）`).join("、")}。{lit.length === 1 && on.length === 0 && "只亮一种，参考价值有限。"}</p>}
          {fragile && f.score !== null && f.score >= f.threshold && (
            <p>{on.length ? "另外" : "不过"}，<b>市场眼下比较脆弱</b>。过去这种时候，出现大跌的情况比平时多。<a href="#fragile">看看怎么回事</a></p>
          )}
          {data.subscribe_enabled && (membership === "active"
            ? <p>你已经订阅了，要紧的信号出现时会发邮件告诉你。</p>
            : <a href="#subscribe" className={styles.button}>{membership === "pending" ? "还差一步，去邮箱确认" : "要紧的信号，发邮件告诉我"}</a>)}
        </div>
        <Lamps signals={lanes} today={data.as_of} term={season.name} onPick={setOpen} />
      </div>

      <Divider term={season.name} />
      <section aria-labelledby="lanes-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="lanes-title">几种信号一起亮，后来怎样？</h2>
          <p>{combo && `单独一种见顶信号，大多不太准。但 2019 年以来，三种以上一起亮过 ${combo.record.n} 次，其中 ${combo.record.hits} 次后来大盘跌了 10% 以上。`}</p>
          <p>灰线是大盘，每个圆点是一起亮的那天。</p>
        </div>
        {combo && <Where data={data} signal={combo} />}
        {combo && <Past signal={combo} />}
        <div className={styles.both}>
          <Together data={data} />
          <div>
            <h3>别太当真的地方</h3>
            <p>这些信号是看过历史以后挑出来的，叠在一起当然好看。</p>
            <p>我们换过一种更严的算法：每一天只准用当时已经证明有用的信号。这样算，2019 年以来凑够三种的 22 次里，应验了 11 次，只比随便挑一天的 44% 好一点。</p>
            <p>见底信号叠在一起，我们也算过：亮的次数多了，准确率没有提高。</p>
          </div>
        </div>
        <details className={styles.deep}>
          <summary>想看每一种分别在什么时候亮</summary>
          <p>一行是一种信号，有颜色的一段就是它亮着的时候。竖着看，同一个时间里有颜色的行越多，说明一起亮的越多。</p>
          <Timeline data={data} />
        </details>
      </section>

      <Divider term={season.name} />
      <section aria-labelledby="record-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="record-title">每一种，过去准不准？</h2>
          <p>大数字是 2019 年以来应验的比例，按它从高到低排。{STRONG}% 以上的，用实心色块标出来。</p>
          <p>三个月里大盘从高点跌 10% 以上（见底信号是从低点涨 10% 以上），就算应验。次数越少，比例越可能是碰巧。</p>
        </div>
        {groups.map((g) => (
          <div key={g.title} className={`${styles.group} ${side(g.leans)}`}>
            <h3>{g.title}</h3>
            {g.items[0] && <p className={styles.soft}>作个参考：不看信号，随便挑一天，后来有{swing(g.items[0])}的，2019 年以来是 {g.items[0].record.base_pct}%，2006 到 2018 年是 {g.items[0].earlier.base_pct}%。</p>}
            {g.items.map((s) => <Row key={s.id} signal={s} open={open === s.id} onToggle={() => setOpen(open === s.id ? null : s.id)} />)}
          </div>
        ))}
        <p className={styles.ledger}><Link href="/sentiment/record">看成绩单：每一次出现，后来怎样</Link></p>
        <p className={styles.soft}>只有{mailing.map((s) => `「${s.name}」`).join("、")}会单独发邮件，其余的写在每周小结里。</p>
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
            <div><dt>这能预测涨跌吗？</dt><dd>不能保证。它说的是后面风险或机会变大了，说不出哪天是顶、哪天是底。我们试过几千种写法，留下这{zh(lanes.length)}种，有几种过去看着准，多半有运气的成分。2019 年以来，2022 年 6 月、2023 年 2 月、2024 年 5 月和 2026 年 8 月开始的四次大跌，「高位撤离稳健股」都没有提前亮。</dd></div>
            <div><dt>大跌之前，有没有明显的征兆？</dt><dd>我们把 2006 年以来的二十多次大跌倒着查过，再和当时看着很像、后来却没有大跌的日子比。单看任何一样，都分不出真假。所以这里只能说“更容易”，说不了“一定”。</dd></div>
            <div><dt>会告诉我该买还是该卖吗？</dt><dd>不会。这里只告诉你现在亮着什么，以及以前亮了以后发生过什么。这不是投资建议。</dd></div>
            <div><dt>“三个月”怎么算？</dt><dd>60 个交易日，从出现的第二天收盘算起。每次满三个月，就把结果记到成绩单里，比例也跟着变。同一种信号，60 个交易日内只算一次。</dd></div>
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
