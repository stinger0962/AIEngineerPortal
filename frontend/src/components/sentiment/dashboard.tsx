"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { getSnapshot, subscribe, type Signal, type Snapshot } from "@/lib/sentiment/api";
import { Strips } from "./strips";
import styles from "./sentiment.module.css";

function Bar({ value, mark }: { value: number | null; mark?: number }) {
  return (
    <span className={styles.bar} aria-hidden="true">
      {value !== null && <span style={{ width: `${value}%` }} />}
      {mark !== undefined && <i style={{ left: `${mark}%` }} />}
    </span>
  );
}

function SignalRow({ signal }: { signal: Signal }) {
  const { record, state_record: state } = signal;
  return (
    <article className={styles.signal}>
      <div>
        <h3>{signal.name}</h3>
        <p className={signal.active ? styles.on : styles.off}>
          <span aria-hidden="true">{signal.active ? "●" : "○"}</span> {signal.active ? "已触发" : "未触发"}
        </p>
      </div>
      <div>
        <p>{signal.summary}</p>
        <p>
          历史上首次触发 {record.n} 次，其中 <b>{record.hits} 次</b>，{signal.outcome}。
          {record.base_pct !== null && <>平时的概率约 {record.base_pct}%。</>}
        </p>
        {state && (
          <p>
            {state.since} 年以来，处于触发状态的交易日中有 <b>{state.active_pct}%</b> {signal.outcome}，平时为 {state.base_pct}%。刚触发的那一刻并不比平时更准，持续处于高位才有参考价值。
          </p>
        )}
        {signal.tier === "watch" && <p className={styles.muted}>观察信号，样本少，没有通过严格的样本外检验。</p>}
        <details className={styles.details}>
          <summary>历次触发</summary>
          <ul className={styles.firings}>
            {[...signal.firings].reverse().map((f) => (
              <li key={f.day}><time>{f.day}</time><span>{f.outcome === null ? "未满 60 个交易日" : `${f.outcome > 0 ? "+" : ""}${f.outcome}%`}</span></li>
            ))}
          </ul>
          <p className={styles.muted}>{signal.id === "fragility" ? "数字为随后 60 个交易日内的最大跌幅。" : "数字为 60 个交易日后的涨跌幅。"}</p>
        </details>
      </div>
    </article>
  );
}

function Subscribe({ enabled }: { enabled: boolean }) {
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
      <h2 id="subscribe-title">信号出现时收邮件</h2>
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
      {enabled && state !== "done" && <p>只在上面两个信号首次触发时发送，随时可以退订。</p>}
    </section>
  );
}

function Content({ data }: { data: Snapshot }) {
  const { fragility: f } = data;
  const high = f.score !== null && f.score >= f.threshold;
  const state = data.signals.find((s) => s.id === "fragility")?.state_record;
  const stale = (Date.now() - Date.parse(data.as_of)) / 86_400_000 > 12;
  return (
    <>
      <header className={styles.top}>
        <p className={styles.brand}>A 股情绪</p>
        <p>数据截至 {data.as_of}</p>
        <a href="#subscribe">订阅邮件</a>
      </header>
      {stale && <p role="status" className={styles.stale}>数据已超过 12 天没有更新，下面的状态可能已经过时。</p>}
      <section className={styles.hero}>
        <div>
          <h1>市场脆弱度 {f.score ?? "暂无"}{f.score !== null && (high ? "，处于高位" : "，未到高位")}</h1>
          {state && (
            <p>
              2019 年以来，脆弱度在 {f.threshold} 以上时，有 {state.active_pct}% 的交易日随后 60 个交易日内跌超 8%，平时为 {state.base_pct}%。它提示风险大小，不预测涨跌。
            </p>
          )}
        </div>
        <dl className={styles.parts}>
          {f.parts.map((p) => (
            <div key={p.id}><dt>{p.name}</dt><dd>{p.percentile ?? "暂无"}</dd><Bar value={p.percentile} /></div>
          ))}
          <p className={styles.muted}>数字为近三年分位数，越高越紧张。</p>
        </dl>
      </section>
      <Strips
        history={data.history} threshold={f.threshold}
        divergence={data.signals.find((s) => s.id === "margin_divergence")?.firings.map((x) => x.day) ?? []}
      />
      <section aria-labelledby="signals-title">
        <h2 id="signals-title">会发邮件的信号</h2>
        {data.signals.map((s) => <SignalRow key={s.id} signal={s} />)}
      </section>
      <section aria-labelledby="readings-title">
        <h2 id="readings-title">市场温度</h2>
        <p className={styles.muted}>近三年分位数，只描述现状，不发邮件。</p>
        <div className={styles.readings}>
          {data.readings.map((r) => (
            <div key={r.id}>
              <span><b>{r.name}</b><small>{r.unit}</small></span>
              <span className={styles.num}>{r.value === null ? "暂无" : r.value.toLocaleString("zh-CN")}</span>
              <Bar value={r.percentile} />
              <span className={styles.num}>{r.percentile === null ? "" : `${r.percentile} 分位`}</span>
            </div>
          ))}
        </div>
      </section>
      <Subscribe enabled={data.subscribe_enabled} />
      <footer className={styles.foot}>
        <p>
          数据来自中证指数、东方财富和上海证券交易所。最新日期：{Object.entries(data.source_days).map(([k, v]) => `${k} ${v ?? "暂无"}`).join("，")}。
        </p>
        <p>
          共检验了 11 条候选规则：用 2005 至 2018 年的数据设计，再用 2019 年以后的数据检验一次。只有市场脆弱度达到事先定下的标准，而且优势不大；如果把 11 条放在一起校正，它也不再显著。历史不代表将来，本页不构成投资建议。
        </p>
      </footer>
    </>
  );
}

export function SentimentDashboard() {
  const { data, error, isPending, refetch } = useQuery({ queryKey: ["sentiment"], queryFn: getSnapshot, staleTime: 300_000 });
  return (
    <main className={styles.page}>
      {data ? <Content data={data} /> : (
        <div className={styles.action}>
          <h1>A 股情绪</h1>
          {isPending ? <p role="status">正在读取数据</p> : (
            <><p role="alert">{(error as Error)?.message || "数据读取失败"}</p><button className={styles.button} onClick={() => refetch()}>重新读取</button></>
          )}
        </div>
      )}
    </main>
  );
}
