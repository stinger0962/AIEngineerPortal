"use client";

import { Fragment, useEffect, useRef, useState } from "react";

import { remember, useMembership } from "@/lib/sentiment/membership";
import { subscribe, type Signal, type Snapshot } from "@/lib/sentiment/api";
import type { Season } from "@/lib/sentiment/season";
import { Appeared, charmCall, Divider, Hanging, title } from "./charm";
import { Page } from "./page";
import { Money, State, verdict } from "./state";
import { Timeline, Together } from "./timeline";
import { Past, recent, WhereAndPast } from "./past";
import { date, Early, month, monthDay } from "./trend";
import styles from "./sentiment.module.css";

const rate = (s: Signal) => (s.record.n ? s.record.hits / s.record.n : -1);
const byRate = (a: Signal, b: Signal) => rate(b) - rate(a) || b.record.n - a.record.n;
const STRONG = 80;
/** 命中率。只出现过几次的不算数，不参加高亮。 */
const percent = (t: { n: number; hits: number }) => (t.n ? Math.round((100 * t.hits) / t.n) : null);
const strong = (t: { n: number; hits: number }) => t.n >= 5 && (percent(t) ?? 0) >= STRONG;
const side = (leans: Signal["leans"]) => (leans === "down" ? styles.peakSide : styles.troughSide);
const move = (leans: Signal["leans"]) => (leans === "down" ? "从高点回撤" : "从低点反弹");
const named = (list: Signal[]) => list.map((s) => `「${s.name}」`).join("");
/** 试用的只在这里露名字，得先说清是见顶还是见底。 */
const namedBySide = (list: Signal[]) => (["down", "up"] as const).map((leans) => list.filter((s) => s.leans === leans)).filter((g) => g.length).map((g) => kind(g[0]) + named(g)).join("和");
const isLit = (s: Signal, today: string) => s.lit.at(-1)?.[1] === today;
const lamp = (s: Signal, today: string) => (isLit(s, today) ? "亮着" : s.active === null ? "等数据" : "没亮");
const kind = (s: Signal) => (s.leans === "down" ? "见顶信号" : "见底信号");
/** 只看一天的信号，三个月内又达到条件：最近这次不另计次数，返回上一次计了数的日子。 */
const repeated = (s: Signal) => {
  const counted = s.firings.at(-1)?.day;
  return counted && s.again?.last && s.again.last > counted ? counted : null;
};
const tally = (again: { days: number; misses: number }) => `命中 ${again.days - again.misses} 天${again.misses ? `，落空 ${again.misses} 天` : ""}`;
/** 首屏用的一句历史成绩。 */
const past = (s: Signal) => {
  const before = repeated(s);
  if (!before) return `2019 年以来有结果的 ${s.record.n} 次里命中 ${s.record.hits} 次`;
  return `${monthDay(s.again!.last!)}又出现，离 ${monthDay(before)}那次不满三个月，没有另计次数${s.again?.days ? `。2019 年以来，像这样没有另计的有 ${s.again.days} 天，${tally(s.again)}` : ""}`;
};

function Lamps({ signals, trials, today, term, onPick }: { signals: Signal[]; trials: Signal[]; today: string; term: string; onPick: (id: string) => void }) {
  const groups = [
    { leans: "down" as const, title: "见顶信号：过去出现后，大跌比平时多", items: signals.filter((s) => s.leans === "down") },
    { leans: "up" as const, title: "见底信号：过去出现后，反弹比平时多", items: signals.filter((s) => s.leans === "up") },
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
                  <span>{lamp(s, today)}</span>
                  {s.record.n > 0 && <em className={strong(s.record) ? styles.high : undefined}>命中率 {percent(s.record)}%</em>}
                </a>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {trials.length > 0 && (
        <section className={styles.trialLamps}>
          <h2>试用中的信号</h2>
          <ul>
            {trials.map((s) => (
              <li key={s.id} className={side(s.leans)}>
                <a href={`#${s.id}`} onClick={() => onPick(s.id)}>
                  <Hanging term={term} lit={isLit(s, today)} />
                  <b>{s.name}</b>
                  <span>{kind(s)}，{lamp(s, today)}</span>
                  {s.record.n > 0 && <em className={strong(s.record) ? styles.high : undefined}>命中率 {percent(s.record)}%</em>}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Temper({ s }: { s: Signal }) {
  const t = s.temper;
  if (!t || t.ahead === undefined) return null;
  const down = s.leans === "down", way = down ? "涨" : "跌";
  const times = t.ahead === 0 ? `没有一次先${way}` : `${t.ahead * 3 < t.hits ? "只有" : "有"} ${t.ahead} 次先${way}了`;
  return (
    <p>
      {t.since} 年以来命中的 {t.hits} 次里，一半以上在 {t.turn_day} 个交易日内掉头{down ? "下跌" : "上涨"}，{times} 3% 以上。{""}
      连落空的也算上，{(s.firings[0]?.day ?? "") < "2019" && `${s.earlier.from ?? 2006} 年以来`}{way}得最多的一次，三个月里{way}了 {t.worst}%。
    </p>
  );
}

function Row({ data, signal: s, open, onToggle }: { data: Snapshot; signal: Signal; open: boolean; onToggle: () => void }) {
  const events = recent(s), { n, hits } = s.record, earlier = s.older ?? s.earlier;
  const pending = events.find((f) => f.hit === null);
  const card = useRef<HTMLElement>(null), edge = useRef<HTMLElement>(null);
  const [passed, setPassed] = useState(false); // 卡片顶边已经滚出屏幕，名字正停在屏幕顶上
  useEffect(() => {
    if (!open || !edge.current) return;
    // 下边界放到无限远，只剩“有没有越过屏幕顶边”一种变化，直接跳转时也不会漏
    const observer = new IntersectionObserver((list) => setPassed(!list[list.length - 1].isIntersecting), { rootMargin: "0px 0px 1000000px 0px" });
    observer.observe(edge.current);
    return () => { observer.disconnect(); setPassed(false); };
  }, [open]);
  function toggle() {
    onToggle();
    // 从中间收起时回到这张卡片，免得一下跳到别的信号
    if (open && passed) requestAnimationFrame(() => card.current?.scrollIntoView({ block: "start" }));
  }
  return (
    <article ref={card} id={s.id} className={`${styles.card} ${open ? styles.opened : ""} ${s.trial ? side(s.leans) : ""} ${strong(s.record) ? styles.strong : ""}`}>
      <i ref={edge} className={styles.edge} aria-hidden="true" />
      <header className={`${styles.head} ${open && passed ? styles.stuck : ""}`}>
        <h4>{title(s.name)}{s.trial && <small>试用中的{kind(s)}</small>}{s.active && <mark>已触发</mark>}</h4>
        <p className={styles.points}><span className={styles.srOnly}>命中率</span><strong>{n ? `${percent(s.record)}%` : "暂无"}</strong></p>
        <button className={styles.more} aria-expanded={open} aria-controls={open ? `${s.id}-more` : undefined} aria-label={`${open ? "收起" : "看走势"}：${s.name}`} onClick={toggle}>{open ? "收起" : "看走势"}</button>
      </header>
      <div className={styles.facts}>
        <div className={styles.what}><p>{s.plain}</p><Early s={s} /></div>
        <div className={styles.past}>
          {n || s.active !== null ? <p>2019 年以来 {n} 次，<b>命中 {hits} 次</b></p> : <p>数据还没到，暂时算不出命中率</p>}
          {!!s.again?.days && <p className={styles.soft}>另有 {s.again.days} 天也达到条件，离上一次不满三个月，没有计入；其中{tally(s.again)}</p>}
          {repeated(s) && isLit(s, data.as_of) && <p className={styles.soft}>{monthDay(s.again!.last!)}又出现，没有另计次数</p>}
          {earlier.n > 0 && <p className={styles.soft}>{earlier.from !== 2018 && `${earlier.from ?? 2006} 到 `}2018 年 {earlier.n} 次，命中 {earlier.hits} 次（{strong(earlier) ? <b>{percent(earlier)}%</b> : `${percent(earlier)}%`}{((earlier.from ?? 2006) > 2006 || (percent(earlier) ?? 0) < (earlier.base_pct ?? 0)) && `，平时 ${earlier.base_pct}%`}）</p>}
          {pending && <p className={styles.soft}>{month(pending.day)}那次还不满三个月，结果待定</p>}
          {s.trial && <p className={styles.soft}>{date(s.trial.since)}开始试用，{s.trial.seen ? `之后出现 ${s.trial.seen} 次，${s.trial.n ? `有结果的 ${s.trial.n} 次里命中 ${s.trial.hits} 次` : "还不满三个月"}` : "之后还没再出现过"}</p>}
        </div>
      </div>
      {open && (
        <div id={`${s.id}-more`} className={styles.story}>
          <Temper s={s} />
          <Past data={data} signal={s} />
          <details><summary>计算规则</summary><p>{s.rule}</p></details>
        </div>
      )}
    </article>
  );
}

function Subscribe({ names }: { names: string }) {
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
        <h2 id="subscribe-title">{membership === "active" ? "已订阅" : membership === "pending" ? "请到邮箱确认订阅" : "信号出现，邮件提醒"}</h2>
        <p>{names}出现时单独发邮件，同一个信号三个月内只提醒一次。其余信号写在周报里，试用中的除外。</p>
        <p>邮箱只用来发送提醒和周报，不会提供给任何人。每封邮件都能退订。</p>
      </div>
      <div>
        {membership === "active" ? (
          <div role="status" className={styles.joined}>
            <p>信号出现时会发到你的邮箱。退订请点邮件底部的“退订”。</p>
            <button className={styles.plain} onClick={() => remember("none")}>更换邮箱或选项</button>
          </div>
        ) : membership === "pending" ? (
          <div role="status" className={styles.joined}>
            <p>确认邮件已发出，点里面的“确认订阅”就行。没收到请看看垃圾邮件。已经订阅过的邮箱不会重复收到确认邮件。</p>
            <button className={styles.button} onClick={() => remember("active")}>已确认</button>
            <button className={styles.plain} onClick={() => remember("none")}>更换邮箱</button>
          </div>
        ) : (
          <form onSubmit={submit}>
            <label htmlFor="email">邮箱</label>
            <input id="email" type="email" required maxLength={254} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className={styles.button} disabled={busy}>订阅</button>
            <label className={styles.check}><input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} />同时订阅周报（每周末一封）</label>
            <button type="button" className={styles.plain} onClick={() => remember("active")}>已经订阅过</button>
          </form>
        )}
        <p role="alert" className={styles.error}>{error}</p>
      </div>
    </section>
  );
}

function Content({ data: raw, season }: { data: Snapshot; season: Season }) {
  const data = { ...raw, signals: [...raw.signals].sort(byRate) };
  const membership = useMembership();
  const mailing = data.signals.filter((s) => s.mails), lanes = data.signals.filter((s) => s.kind !== "combo" && s.kind !== "trial");
  const trials = data.signals.filter((s) => s.kind === "trial"), trying = trials.filter((s) => isLit(s, data.as_of));
  const combo = data.signals.find((s) => s.kind === "combo");
  const groups = [
    { leans: "down" as const, title: "见顶信号", items: data.signals.filter((s) => s.leans === "down" && s.kind !== "trial") },
    { leans: "up" as const, title: "见底信号", items: data.signals.filter((s) => s.leans === "up" && s.kind !== "trial") },
  ].filter((g) => g.items.length);
  const usual = groups.map((g) => `${move(g.leans)} 10% 以上的概率是 ${g.items[0].record.base_pct}%`).join("，");
  const [open, setOpen] = useState<string[]>([]);
  const all = open.length === data.signals.length;
  const stale = (Date.now() - Date.parse(data.as_of)) / 86_400_000 > 12;
  const on = mailing.filter((s) => s.active), lit = lanes.filter((s) => isLit(s, data.as_of) && !on.includes(s));
  const waiting = mailing.some((s) => s.active === null);
  const state = verdict(data);
  const [, m, d] = data.as_of.split("-").map(Number);
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}>
          <p><b>A 股情绪</b></p>
          <p className={styles.term}>节气 <b>{season.name}</b></p>
          <p>数据截至 {m} 月 {d} 日收盘</p>
        </header>
        {stale && <p role="status" className={styles.stale}>数据已经超过 12 天没有更新，下面的内容可能过时。</p>}
        <h1>{on.length === 1 ? <Appeared name={on[0].name} /> : on.length ? `${on.length} 个信号同时出现` : state ? state.headline : "今天没有新信号"}</h1>
        {state && <State data={data} />}
        <div className={styles.intro}>
          {on.map((s) => <Fragment key={s.id}><p><b>{s.name}</b>：{past(s)}；平时的概率是 {s.record.base_pct}%。</p><Early s={s} /></Fragment>)}
          <p>
            {waiting && !on.length && "部分数据还没到，今天的信号稍后更新。"}
            {lit.length ? <>{on.length ? "另外还亮着" : "眼下亮着"}{named(lit)}{lit.length === 1 && <>，属于{lit[0].leans === "down" ? "见顶" : "见底"}信号，{past(lit[0])}</>}。</> : !on.length && !waiting && (trying.length ? `正式信号最近一个月都没亮，只有试用中的${namedBySide(trying)}亮着。` : "最近一个月没有信号亮起。")}
            {lit.length === 1 && !on.length && (lit[0].record.n < 5 ? "次数太少，参考价值有限。" : "单独一个信号，参考价值有限。")}
            {trying.length > 0 && (lit.length || on.length || waiting) ? `试用中的${namedBySide(trying)}${lit.length || on.length ? "也" : ""}亮着。` : ""}
          </p>
          <p>每天收盘后检查 {lanes.length} 个正式信号{trials.length > 0 && `和 ${trials.length} 个试用信号`}，哪个出现了，下面对应的那{charmCall(season.name)}就亮一个月。本站说的大盘指中证全指，涵盖绝大部分 A 股。</p>
          {data.subscribe_enabled && (membership === "active"
            ? <p>你已订阅，信号出现时会收到邮件。</p>
            : <a href="#subscribe" className={styles.button}>{membership === "pending" ? "去邮箱确认订阅" : "订阅提醒"}</a>)}
        </div>
        <Lamps signals={lanes} trials={trials} today={data.as_of} term={season.name} onPick={(id) => setOpen((now) => (now.includes(id) ? now : [...now, id]))} />
      </div>

      <Divider term={season.name} />
      <section aria-labelledby="record-title" className={styles.band}>
        <div className={styles.headRow}>
          <div className={styles.lead}>
            <h2 id="record-title">信号的历史命中率</h2>
            <p>见顶信号出现后三个月内，大盘从期间最高点回撤 10% 以上，算命中；见底信号反过来，从最低点反弹 10% 以上算命中。命中了，大盘也不一定比信号出现那天低：要是先涨了一大截再回撤，点位可能还更高。见底信号同理。</p>
            <p>大字是 2019 年以来的命中率，次数越少，偶然性越大。这 {lanes.length} 个信号是从几千种算法里挑出来的，有的可能只是碰巧准。</p>
          </div>
          <button className={styles.link} onClick={() => setOpen(all ? [] : data.signals.map((s) => s.id))}>{all ? "全部收起" : "全部展开"}</button>
        </div>
        {groups.map((g) => (
          <div key={g.title} className={`${styles.group} ${side(g.leans)}`}>
            <h3>{g.title}</h3>
            <p className={styles.soft}>平时三个月内，大盘{move(g.leans)} 10% 以上的概率：2019 年以来 {g.items[0].record.base_pct}%，2006 到 2018 年 {(g.items.find((s) => (s.earlier.from ?? 2006) === 2006) ?? g.items[0]).earlier.base_pct}%。</p>
            {g.items.map((s) => <Row key={s.id} data={data} signal={s} open={open.includes(s.id)} onToggle={() => setOpen((now) => (now.includes(s.id) ? now.filter((id) => id !== s.id) : [...now, s.id]))} />)}
          </div>
        ))}
        {trials.length > 0 && (
          <div className={`${styles.group} ${styles.trials}`}>
            <h3>试用中的信号</h3>
            <p className={styles.soft}>这 {trials.length} 个是新加的，按 2019 年以后的行情挑出来的。2019 年以来命中率都比平时高，但复查没有全部过关，所以先试用：不算进共振，也不发邮件。以后还准就转正，不准就撤下。</p>
            <p className={styles.soft}>平时三个月内，大盘{usual}。</p>
            {trials.map((s) => <Row key={s.id} data={data} signal={s} open={open.includes(s.id)} onToggle={() => setOpen((now) => (now.includes(s.id) ? now.filter((id) => id !== s.id) : [...now, s.id]))} />)}
          </div>
        )}
      </section>

      {combo && (
        <>
          <Divider term={season.name} />
          <section aria-labelledby="lanes-title" className={styles.band}>
            <div className={styles.lead}>
              <h2 id="lanes-title">见顶信号共振</h2>
              <p>同时亮着三个及以上见顶信号，叫共振。2019 年以来有过 {combo.record.n} 次，命中 {combo.record.hits} 次。见底信号没有做共振，因为同时亮几个，并不比只亮一个更准。</p>
            </div>
            <div className={styles.panel}>
              <WhereAndPast data={data} signal={combo} />
            </div>
            <div className={styles.panel}><Together data={data} /></div>
            <details className={styles.deep}>
              <summary>每个信号亮过的时段</summary>
              <p>一行一个信号，色块是亮着的时段，不含试用中的信号。</p>
              <Timeline data={data} />
            </details>
          </section>
        </>
      )}

      <Divider term={season.name} />
      <State data={data} full />

      <Divider term={season.name} />
      <Money data={data} />

      <Divider term={season.name} />
      <div className={styles.band}>
        {data.subscribe_enabled && <div className={styles.panel}><Subscribe names={named(mailing)} /></div>}
        <footer className={styles.foot}>
          <h2>常见问题</h2>
          <dl>
            <div><dt>能预测涨跌吗？</dt><dd>不能。信号出现，只说明过去这种时候大跌（或大反弹）比平时多，指不出哪天见顶、哪天见底。2022 年 6 月、2023 年 2 月、2024 年 5 月和 2026 年 8 月开始的四次大跌，「红利股遭冷落」事先都没有亮。</dd></div>
            <div><dt>大跌之前有明显征兆吗？</dt><dd>没有靠得住的征兆。我们翻了 2006 年以来的二十多次大跌，又找来当时情形差不多、后来却没跌的日子对着比，单看哪个指标，都分不出哪次真会跌。所以这里的信号只能参考，不能当预报。</dd></div>
            <div><dt>会给买卖建议吗？</dt><dd>不会。这里只有数据和历史记录，不构成投资建议。</dd></div>
            <div><dt>“三个月”怎么算？</dt><dd>60 个交易日，从信号出现后的下一个交易日收盘算起。同一个信号 60 个交易日内只计一次，满期后命中率自动更新。</dd></div>
            <div><dt>会收集我的信息吗？</dt><dd>网站只统计每天的访问次数和来源网站，不用 cookie，也不识别访客。网站用的 Cloudflare 会统计访问量和打开速度，同样不用 cookie。订阅后会保存邮箱、所选邮件、来源网站，以及订阅和退订时间。“已订阅”的状态记在你自己的浏览器里，不含邮箱。</dd></div>
            <div><dt>页面颜色为什么会变？</dt><dd>颜色和图案跟着二十四节气换，和行情无关。现在是{season.name}，{season.nextDay}换成{season.next}。</dd></div>
            <div><dt>数据来自哪里？</dt><dd>中证指数、东方财富和上海证券交易所。各项数据更新到：{Object.entries(data.source_days).map(([k, v]) => `${k} ${v ? monthDay(v) : "暂无"}`).join("，")}。{data.failed_sources.length > 0 && "部分数据这次没有取到，稍后自动重试。"}</dd></div>
          </dl>
        </footer>
      </div>
    </>
  );
}

export function SentimentDashboard({ season }: { season: Season }) {
  return <Page>{(data) => <Content data={data} season={season} />}</Page>;
}
