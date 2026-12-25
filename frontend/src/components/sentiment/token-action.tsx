"use client";

import Link from "next/link";
import { useState } from "react";

import { confirmSubscription, unsubscribe } from "@/lib/sentiment/api";
import { remember } from "@/lib/sentiment/membership";
import styles from "./sentiment.module.css";

const COPY = {
  confirm: { title: "确认订阅", text: "确认后，要紧的信号出现时会发邮件告诉你。", button: "确认订阅", done: "订阅好了", run: confirmSubscription },
  unsubscribe: { title: "退订", text: "退订后不会再收到任何邮件。", button: "退订", done: "已退订", run: unsubscribe },
};

// 需要点一次按钮：邮箱安全扫描会自动打开链接，不能让打开页面就生效。
export function TokenAction({ kind, token, fromWeekly = false }: { // fromWeekly：从小结邮件来退订，或从“重新收每周小结”的邮件来确认
  kind: keyof typeof COPY; token: string; fromWeekly?: boolean }) {
  const resume = kind === "confirm" && fromWeekly, leaving = kind === "unsubscribe" && fromWeekly;
  const copy = resume ? { ...COPY.confirm, title: "重新收每周小结", text: "确认后，每个周末会收到一封小结。", button: "确认", done: "好了" } : COPY[kind];
  const [state, setState] = useState<"idle" | "busy" | "done" | "partial">("idle");
  const [error, setError] = useState("");

  async function run(weeklyOnly = false) {
    setState("busy");
    setError("");
    try {
      const after = await (weeklyOnly ? unsubscribe(token, true) : resume ? confirmSubscription(token, true) : copy.run(token));
      remember(after.status === "active" ? "active" : "none");
      setState(weeklyOnly && after.status === "active" ? "partial" : "done");
    } catch (e) {
      setError(e instanceof Error ? e.message : "请求失败，请稍后再试");
      setState("idle");
    }
  }

  return (
    <main className={`${styles.page} ${styles.action}`}>
      <h1>{state === "done" ? copy.done : state === "partial" ? "小结停了" : copy.title}</h1>
      {state === "partial" && <p>以后只在要紧的信号出现时发邮件。连提醒也不想收的话，点下面的按钮。</p>}
      {state === "done" && kind === "confirm" && <p>{resume ? "这个周末起会收到小结。" : "要紧的信号出现时，会发到你的邮箱。"}</p>}
      {(state === "idle" || state === "busy") && <p>{token ? copy.text : "链接不完整，请从邮件里重新打开。"}</p>}
      {leaving && token && (state === "idle" || state === "busy") && (
        <button className={styles.button} onClick={() => run(true)} disabled={state === "busy"}>只停每周小结</button>
      )}
      {state !== "done" && token && (
        <button className={styles.button} onClick={() => run()} disabled={state === "busy"}>{leaving ? "全部退订" : copy.button}</button>
      )}
      <p role="alert" className={styles.error}>{error}</p>
      <Link href="/sentiment">查看 A 股情绪</Link>
    </main>
  );
}
