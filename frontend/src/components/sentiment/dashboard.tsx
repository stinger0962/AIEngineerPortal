"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { getSnapshot, NotReady, subscribe, type Signal, type Snapshot } from "@/lib/sentiment/api";
import { Board } from "./board";
import { Trend } from "./trend";
import styles from "./sentiment.module.css";

const SINCE = "2019-01-01"; // 计分起点
const DIGITS = "零一二三四五六七八九十";
const zh = (n: number) => (n === 2 ? "两" : DIGITS[n] ?? String(n));

function headline(mailing: Signal[]): string {
  const on = mailing.filter((s) => s.active);
  if (on.length > 2) return `${zh(on.length)}条信号同时亮着`;
  if (on.length) return `${on.map((s) => s.name).join("、")}，亮着`;
  if (mailing.some((s) => s.active === null)) return "部分数据没更新，暂时看不准";
  return `${zh(mailing.length)}条信号，现在都没亮`;
}

const PX = 4.6; // 每 1% 的像素高，所有信号共用，柱子可以互相比较

/** 每次触发后的涨跌。红涨绿跌；实心为说中，空心为没说中。只标出最大的一根。 */
function Outcomes({ signal, depth }: { signal: Signal; depth: number }) {
  const events = signal.firings.filter((f) => f.day >= SINCE && f.outcome !== null).map((f) => ({ ...f, v: f.outcome as number }));
  const rise = Math.max(0, ...events.map((f) => f.v));
  const peak = events.reduce((m, f) => (Math.abs(f.v) > Math.abs(m) ? f.v : m), 0);
  const label = events.map((f) => `${f.day} ${f.v}%`).join("，");
  return (
    <div className={styles.outcomes} style={{ "--zero": `${rise * PX + 24}px`, paddingTop: "var(--zero)", paddingBottom: depth * PX + 24 } as React.CSSProperties} role="img" aria-label={`每次触发后 60 个交易日的涨跌：${label}`}>
      {events.map((f) => (
        <span key={f.day} title={`${f.day}：${f.v > 0 ? "+" : ""}${f.v}%`} className={f.v > 0 ? styles.rise : styles.fall}>
          <i className={f.hit ? styles.solid : styles.hollow} style={{ height: Math.max(4, Math.abs(f.v) * PX) }}>
            {f.v === peak && <em>{f.v > 0 ? "+" : ""}{f.v}%</em>}
          </i>
        </span>
      ))}
    </div>
  );
}

function Record({ signal, depth }: { signal: Signal; depth: number }) {
  const { record: r } = signal;
  const dip = signal.id === "fragility"; // 这一条看的是期间最低点，不是期末涨跌
  const verb = dip ? "在 60 个交易日内跌超 8%" : signal.leans === "up" ? "随后上涨" : "随后下跌";
  return (
    <article className={styles.record}>
      <header>
        <h3>{signal.name}</h3>
        <strong>{signal.score ?? "暂无"}<small>分</small></strong>
      </header>
      <Outcomes signal={signal} depth={depth} />
      <div className={styles.verdict}>
        <p>
          2019 年以来触发并满 60 个交易日 {r.n} 次，<b>{r.hits} 次{verb}</b>
          {r.base_pct !== null && <>，随便挑一天是 {r.base_pct}%</>}
        </p>
        {dip && <p className={styles.soft}>柱子是 60 个交易日内的最大跌幅。</p>}
        {signal.hindsight && <p className={styles.soft}>规则是看过历史之后才定的，分数偏乐观。</p>}
        <details>
          <summary>怎么算的，哪天触发过</summary>
          <p>{signal.summary}</p>
          <ol>
            {[...signal.firings].reverse().map((f) => (
              <li key={f.day}><time>{f.day}</time><span>{f.outcome === null ? "未满 60 日" : `${f.outcome > 0 ? "+" : ""}${f.outcome}%`}</span></li>
            ))}
          </ol>
          <p className={styles.soft}>从触发次日收盘算起。{SINCE.slice(0, 4)} 年以前的触发不计分。</p>
        </details>
      </div>
    </article>
  );
}

function Position({ name, note, percentile }: { name: string; note?: string; percentile: number | null }) {
  return (
    <div className={styles.position}>
      <dt>{name}{note && <small>{note}</small>}</dt>
      <dd>
        <span className={styles.track} aria-hidden="true">{percentile !== null && <i style={{ left: `${percentile}%` }} />}</span>
        <b>{percentile ?? "暂无"}</b>
      </dd>
    </div>
  );
}

function Subscribe({ enabled, mailScore }: { enabled: boolean; mailScore: number }) {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setState("busy");
    setError("");
    try {
      await subscribe(email);
      setState("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "请求失败，请稍后再试");
      setState("idle");
    }
  }

  return (
    <section id="subscribe" className={styles.subscribe} aria-labelledby="subscribe-title">
      <div>
        <h2 id="subscribe-title">灯一亮，发邮件给你</h2>
        <p>只发 {mailScore} 分以上的信号，随时可以退订。</p>
      </div>
      <div>
        {!enabled ? <p>邮件订阅还没有开放。</p> : state === "done" ? (
          <p role="status">请到邮箱里点击确认链接。没收到的话，看看垃圾邮件。</p>
        ) : (
          <form onSubmit={submit}>
            <label htmlFor="email">邮箱</label>
            <input id="email" type="email" required maxLength={254} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className={styles.button} disabled={state === "busy"}>订阅</button>
          </form>
        )}
        <p role="alert" className={styles.error}>{error}</p>
      </div>
    </section>
  );
}

function Content({ data }: { data: Snapshot }) {
  const { fragility: f, history: h } = data;
  const mailing = data.signals.filter((s) => s.mails);
  const paused = data.signals.filter((s) => !s.mails && s.id !== "fragility");
  const state = data.signals.find((s) => s.id === "fragility")?.state_record;
  const stale = (Date.now() - Date.parse(data.as_of)) / 86_400_000 > 12;
  const depth = Math.max(0, ...[...mailing, ...paused].flatMap((x) => x.firings.filter((f) => f.day >= SINCE).map((f) => -(f.outcome ?? 0))));
  return (
    <>
      <div className={styles.sky}>
        <header className={styles.top}>
          <p><b>A 股情绪</b> {data.as_of}</p>
          <a href="#subscribe">订阅邮件</a>
        </header>
        {stale && <p role="status" className={styles.stale}>数据已超过 12 天没有更新，下面的状态可能已经过时。</p>}
        <h1>{headline(mailing)}</h1>
        <Board history={h} signals={mailing.length ? mailing : data.signals} />
      </div>

      <section aria-labelledby="record-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="record-title">亮过之后，市场怎么走</h2>
          <p>每根柱是一次触发后 60 个交易日的涨跌，红涨绿跌，空心是没说中。</p>
        </div>
        <div className={styles.records}>
          {[...mailing, ...paused].map((s) => <Record key={s.id} signal={s} depth={depth} />)}
        </div>
      </section>

      <section aria-labelledby="money-title" className={`${styles.band} ${styles.tint}`}>
        <div className={styles.lead}><h2 id="money-title">谁在买，谁在卖</h2></div>
        <div className={styles.trends}>
          <Trend day={h.day} values={h.margin} name="融资余额" note="借钱买股票的人" format={(v) => `${(v / 1e4).toFixed(2)} 万亿`} />
          <Trend day={h.day} values={h.etf} name="宽基 ETF 份额" note="沪深 300、上证 50、中证 500 三只，大资金常用" format={(v) => `${v.toFixed(0)} 亿份`} />
        </div>
      </section>

      <section aria-labelledby="temp-title" className={styles.band}>
        <div className={styles.lead}>
          <h2 id="temp-title">现在处在什么位置</h2>
          <p>和自己过去三年比，0 是最低，100 是最高。这些只描述现状，不发邮件。</p>
        </div>
        <div className={styles.temps}>
          <div>
            <h3>资金与估值</h3>
            <dl>{data.readings.map((r) => <Position key={r.id} name={r.name} note={r.value === null ? undefined : `${r.value.toLocaleString("zh-CN")}（${r.unit}）`} percentile={r.percentile} />)}</dl>
          </div>
          <div>
            <h3>市场脆弱度 {f.score ?? "暂无"}{f.score !== null && f.score >= f.threshold && "，偏高"}</h3>
            <dl>{f.parts.map((p) => <Position key={p.id} name={p.name} percentile={p.percentile} />)}</dl>
            {state && <p className={styles.soft}>2019 年以来，脆弱度在 {f.threshold} 以上的日子里，{state.active_pct}% 随后 60 个交易日内跌超 8%，平时是 {state.base_pct}%。</p>}
          </div>
        </div>
      </section>

      <div className={styles.sky}>
        <Subscribe enabled={data.subscribe_enabled} mailScore={data.mail_score} />
        <footer className={styles.foot}>
          <p>
            上线前一共试过 19 条规则，当时 6 条在 60 分以上。要留意运气：就算 19 条全靠蒙，平均也会有三四条过线。分数会随新结果变化。历史不代表将来，本页不构成投资建议。
          </p>
          <p>
            数据来自中证指数、东方财富和上海证券交易所。{Object.entries(data.source_days).map(([k, v]) => `${k} ${v ?? "暂无"}`).join("，")}。
            {data.failed_sources.length > 0 && "上次更新有部分数据源没有取到，会自动重试。"}
          </p>
        </footer>
      </div>
    </>
  );
}

function Waiting({ error, onRetry }: { error: Error | null; onRetry: () => void }) {
  const loading = error instanceof NotReady ? error : null;
  return (
    <div className={`${styles.sky} ${styles.waiting}`}>
      {loading ? (
        <>
          <h1>第一次加载历史数据</h1>
          <p role="status">
            {Object.keys(loading.failed).length ? "上次加载没有完成，服务器会自动重试。" : "正在抓取 2005 年以来的行情，大约要 5 到 10 分钟。"}
            好了这一页会自己打开，不用刷新。
          </p>
          {loading.total > 0 && (
            <>
              <progress max={loading.total} value={loading.done} aria-label="加载进度" />
              <p>已完成 {loading.done} / {loading.total} 组数据</p>
            </>
          )}
        </>
      ) : error ? (
        <><h1>暂时读不到数据</h1><p role="alert">{error.message}</p><button className={styles.button} onClick={onRetry}>重新读取</button></>
      ) : <p role="status">正在读取数据</p>}
    </div>
  );
}

export function SentimentDashboard() {
  const { data, error, refetch } = useQuery({
    queryKey: ["sentiment"], queryFn: getSnapshot, staleTime: 300_000, retry: false,
    refetchInterval: (query) => (query.state.data ? false : 15_000),
  });
  const [last, setLast] = useState<Error | null>(null); // 重新请求时 error 会被清空，保留上一次的，避免画面闪动
  if (error && error !== last) setLast(error);
  return <main className={styles.page}>{data ? <Content data={data} /> : <Waiting error={error ?? last} onRetry={() => refetch()} />}</main>;
}
