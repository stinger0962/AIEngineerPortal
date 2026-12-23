"use client";

import Link from "next/link";
import { useState } from "react";

import { confirmSubscription, unsubscribe } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

const COPY = {
  confirm: { title: "确认订阅", text: "确认后，有新苗头出现时会发邮件告诉你。", button: "确认订阅", done: "订阅好了", run: confirmSubscription },
  unsubscribe: { title: "退订", text: "退订后不会再收到任何邮件。", button: "退订", done: "已退订", run: unsubscribe },
};

// 需要点一次按钮：邮箱安全扫描会自动打开链接，不能让打开页面就生效。
export function TokenAction({ kind, token }: { kind: keyof typeof COPY; token: string }) {
  const copy = COPY[kind];
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState("");

  async function run() {
    setState("busy");
    setError("");
    try {
      await copy.run(token);
      setState("done");
    } catch (e) {
      setError(e instanceof Error ? e.message : "请求失败，请稍后再试");
      setState("idle");
    }
  }

  return (
    <main className={`${styles.page} ${styles.action}`}>
      <h1>{state === "done" ? copy.done : copy.title}</h1>
      {state === "done" && kind === "confirm" && <p>有新苗头出现时，会发到你的邮箱。</p>}
      {state !== "done" && <p>{token ? copy.text : "链接不完整，请从邮件里重新打开。"}</p>}
      {state !== "done" && token && (
        <button className={styles.button} onClick={run} disabled={state === "busy"}>{copy.button}</button>
      )}
      <p role="alert" className={styles.error}>{error}</p>
      <Link href="/sentiment">查看 A 股情绪</Link>
    </main>
  );
}
