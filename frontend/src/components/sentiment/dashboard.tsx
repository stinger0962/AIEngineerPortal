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

function grade(score: number): string {
  if (score >= 60) return "较强";
  if (score > 55) return "略强";
  if (score >= 45) return "与基准相当";
  return "弱于基准";
}

const LEANS = { down: "偏跌信号", up: "偏涨信号" };

function StateLabel({ active }: { active: boolean | null }) {
  if (active === null) return <p className={styles.off}>数据未更新，暂无法判断</p>;
  return (
    <p className={active ? styles.on : styles.off}>
      <span aria-hidden="true">{active ? "●" : "○"}</span> {active ? "已触发" : "未触发"}
    </p>
  );
}

function SignalRow({ signal }: { signal: Signal }) {
  const { record, state_record: state } = signal;
  return (
    <article className={styles.signal}>
      <div>
        <h3>{signal.name}</h3>
        <p className={styles.muted}>{LEANS[signal.leans]}</p>
        <StateLabel active={signal.active} />
      </div>
      <div>
        <p>{signal.summary}</p>
        <p>
          2019 年以来触发并已满 60 个交易日的有 {record.n} 次，其中 <b>{record.hits} 次</b>{signal.outcome}。
          {record.base_pct !== null && <>同期随便挑一天，这个概率是 {record.base_pct}%。</>}
        </p>
        {signal.hindsight && <p className={styles.muted}>这条规则是看过历史数据之后才定下的，次数和分数会偏乐观。</p>}
        {state && (
          <p className={styles.muted}>
            刚触发时并不比基准准，所以不发邮件。但处于高位的所有交易日合起来，有 {state.active_pct}% 随后出现这种下跌，平时为 {state.base_pct}%。
          </p>
        )}
        <details className={styles.details}>
          <summary>历次触发</summary>
          <ul className={styles.firings}>
            {[...signal.firings].reverse().map((f) => (
              <li key={f.day}><time>{f.day}</time><span>{f.outcome === null ? "未满 60 个交易日" : `${f.outcome > 0 ? "+" : ""}${f.outcome}%`}</span></li>
            ))}
          </ul>
          <p className={styles.muted}>
            {signal.id === "fragility"
              ? "数字为随后 60 个交易日内最低收盘相对触发次日收盘的涨跌幅，正数表示一直没有跌破。"
              : "数字为触发次日收盘起 60 个交易日的涨跌幅。"}
            2019 年以前的触发不计入分数。
          </p>
        </details>
      </div>
    </article>
  );
}

function Scores({ signals, mailScore }: { signals: Signal[]; mailScore: number }) {
  return (
    <div className={styles.scores}>
      <p className={styles.scale} aria-hidden="true"><span style={{ left: "50%" }}>基准 50</span></p>
      {signals.map((s) => (
        <div key={s.id}>
          <span>{s.name}<small>{s.leans === "up" ? "偏涨" : "偏跌"}</small></span>
          <span className={styles.num}><b>{s.score ?? "暂无"}</b>{s.score !== null && <small>{grade(s.score)}</small>}</span>
          <Bar value={s.score} mark={50} />
        </div>
      ))}
      <p className={styles.muted}>{mailScore} 分以上的信号触发时发邮件，跌破后自动停发。</p>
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
      {enabled && state !== "done" && <p>只在强度 {mailScore} 分以上的信号触发时发送。同一信号持续时，满 60 个交易日会再提醒一次。随时可以退订。</p>}
    </section>
  );
}

function headline(signals: Signal[]): string {
  const strong = signals.filter((s) => s.mails);
  const on = strong.filter((s) => s.active).map((s) => s.name);
  if (on.length) return `${on.join("、")}已触发`;
  if (strong.some((s) => s.active === null)) return "部分数据未更新，暂时无法判断";
  return "强信号暂未触发";
}

function Content({ data }: { data: Snapshot }) {
  const { fragility: f } = data;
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
          <h1>{headline(data.signals)}</h1>
          <p>
            没有信号能做到百分之百准。这里给每个信号打强度分：50 分等于随便挑一天的准确率，赢得越多分越高，触发次数越少越靠近 50 分。
          </p>
        </div>
        <Scores signals={data.signals} mailScore={data.mail_score} />
      </section>
      <Strips
        history={data.history} threshold={f.threshold}
        divergence={data.signals.find((s) => s.id === "margin_divergence")?.firings.map((x) => x.day) ?? []}
      />
      <section aria-labelledby="signals-title">
        <h2 id="signals-title">信号和战绩</h2>
        {data.signals.map((s) => <SignalRow key={s.id} signal={s} />)}
      </section>
      <section aria-labelledby="readings-title">
        <h2 id="readings-title">市场温度</h2>
        <p className={styles.muted}>近三年分位数，只描述现状，单独一项不会触发信号。最后四项合成市场脆弱度。</p>
        <div className={styles.readings}>
          {data.readings.map((r) => (
            <div key={r.id}>
              <span><b>{r.name}</b><small>{r.unit}</small></span>
              <span className={styles.num}>{r.value === null ? "暂无" : r.value.toLocaleString("zh-CN")}</span>
              <Bar value={r.percentile} />
              <span className={styles.num}>{r.percentile === null ? "" : `${r.percentile} 分位`}</span>
            </div>
          ))}
          {f.parts.map((p) => (
            <div key={p.id}>
              <span><b>{p.name}</b><small>市场脆弱度的一项</small></span><span />
              <Bar value={p.percentile} /><span className={styles.num}>{p.percentile === null ? "暂无" : `${p.percentile} 分位`}</span>
            </div>
          ))}
        </div>
      </section>
      <Subscribe enabled={data.subscribe_enabled} mailScore={data.mail_score} />
      <footer className={styles.foot}>
        <p>
          数据来自中证指数、东方财富和上海证券交易所。最新日期：{Object.entries(data.source_days).map(([k, v]) => `${k} ${v ?? "暂无"}`).join("，")}。
          {data.failed_sources.length > 0 && "上次更新有部分数据源没有取到，会自动重试。"}
        </p>
        <p>
          上线前一共给 19 条规则打过分，当时有 6 条在 60 分以上，都列在这里，另外保留了市场脆弱度。要留意运气：就算 19 条全靠蒙，平均也会有三四条超过 60 分。上线后的新结果会不断计入，分数会随之变化。历史不代表将来，本页不构成投资建议。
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
