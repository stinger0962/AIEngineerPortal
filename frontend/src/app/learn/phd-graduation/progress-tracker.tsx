"use client";

import { useState } from "react";
import type { FormEvent } from "react";

const labels = { todo: "未开始", doing: "进行中", done: "已完成", skip: "不适用" } as const;
type State = keyof typeof labels;
type Stage = { id: string; title: string };
type Entry = { stage: string; status: State; updated_at: string };
type Filter = "all" | "open" | "done" | "skip";

const endpoint = "/api/v1/phd-progress";
const tokenPattern = /^[A-Za-z0-9_-]{32,128}$/;
const statusValues = Object.keys(labels) as State[];

function isEntry(value: unknown): value is Entry {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  return typeof row.stage === "string" && typeof row.status === "string" &&
    statusValues.includes(row.status as State) && typeof row.updated_at === "string" &&
    Number.isFinite(Date.parse(row.updated_at));
}

async function request(key: string, path = "", init?: RequestInit) {
  return fetch(endpoint + path, {
    ...init,
    headers: { ...init?.headers, Authorization: `Bearer ${key}` },
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
  });
}

export function ProgressTracker({ stages }: { stages: Stage[] }) {
  const [key, setKey] = useState("");
  const [draft, setDraft] = useState("");
  const [entries, setEntries] = useState<Record<string, Entry>>({});
  const [filter, setFilter] = useState<Filter>("all");
  const [pending, setPending] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  function lock() {
    setKey("");
    setDraft("");
    setEntries({});
    setFilter("all");
    setNotice("");
    setError("");
  }

  async function open(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (pending) return;
    const candidate = draft.trim();
    if (!tokenPattern.test(candidate)) {
      setError("请输入有效的档案访问码。");
      return;
    }
    setPending("open");
    setError("");
    try {
      const res = await request(candidate);
      if (res.status === 503) {
        setError("服务器档案尚未启用，指南仍可正常阅读。");
        return;
      }
      if (res.status === 401) {
        setError("无法打开档案，请核对访问码。");
        return;
      }
      if (!res.ok) throw new Error("fetch");
      const data: unknown = await res.json();
      if (!data || typeof data !== "object" || !("entries" in data) || !Array.isArray(data.entries) ||
          !data.entries.every(isEntry)) throw new Error("response");
      setEntries(Object.fromEntries(data.entries.map((row) => [row.stage, row])));
      setKey(candidate);
      setDraft("");
      setNotice("已读取服务器上的进度。");
    } catch {
      setError("暂时无法读取档案，请重试。");
    } finally {
      setPending(null);
    }
  }

  async function change(stage: Stage, status: State) {
    if (!key || pending || status === (entries[stage.id]?.status ?? "todo")) return;
    setPending(stage.id);
    setError("");
    setNotice("");
    try {
      const res = await request(key, `/${stage.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (res.status === 401) {
        lock();
        setError("访问码已失效，请重新打开档案。");
        return;
      }
      if (!res.ok) throw new Error("save");
      const row: unknown = await res.json();
      if (!isEntry(row) || row.stage !== stage.id || row.status !== status) throw new Error("response");
      setEntries((previous) => ({ ...previous, [row.stage]: row }));
      setNotice(`已保存：「${stage.title}」标为${labels[status]}。`);
    } catch {
      setError("未能确认保存。请重试，或重新打开档案核对。");
    } finally {
      setPending(null);
    }
  }

  const state = (id: string) => entries[id]?.status ?? "todo";
  const count = (status: State) => stages.filter(({ id }) => state(id) === status).length;
  const done = count("done");
  const skipped = count("skip");
  const available = stages.length - skipped;
  const next = stages.find(({ id }) => state(id) === "doing") ?? stages.find(({ id }) => state(id) === "todo");
  const filtered = stages.filter(({ id }) => filter === "all" ||
    (filter === "open" ? ["todo", "doing"].includes(state(id)) : state(id) === filter));

  return (
    <section id="progress" className="scroll-mt-20 space-y-4 rounded-[24px] border border-pine/25 bg-mint/25 p-4 sm:p-6">
      <header className="space-y-2">
        <p className="text-xs font-semibold tracking-widest text-pine">私人档案 · 跨设备</p>
        <h2 className="font-display text-2xl font-semibold">执行进度</h2>
        <p className="text-sm leading-7 text-ink/80">只保存每一步的状态和更新时间。桌面和手机打开的是同一份档案，不需要注册账号。</p>
      </header>
      {!key ? (
        <form onSubmit={open} className="grid max-w-lg gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
          <label htmlFor="phd-archive-code" className="text-sm font-semibold sm:col-span-2">档案访问码</label>
          <input id="phd-archive-code" type="password" autoComplete="off" required maxLength={128}
            value={draft} onChange={(e) => setDraft(e.target.value)} disabled={pending !== null}
            className="min-h-11 min-w-0 rounded-xl border border-ink/25 bg-white px-3 text-base" />
          <button type="submit" disabled={pending !== null} className="min-h-11 rounded-xl bg-pine px-4 text-sm font-semibold text-white disabled:opacity-50">
            {pending ? "正在打开…" : "打开档案"}
          </button>
        </form>
      ) : (
        <>
          <div className="space-y-3 rounded-2xl bg-white/80 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold">{available === 0 ? "无适用步骤" : `${done} / ${available} 个适用步骤已完成`}</p>
              <button type="button" onClick={lock} disabled={pending !== null} className="min-h-11 rounded-xl border border-ink/20 px-3 text-sm">锁定档案</button>
            </div>
            <progress value={done} max={available || 1} aria-label="适用步骤完成进度" className="h-2 w-full accent-pine" />
            <p className="text-sm text-ink/80">{count("doing")} 进行中 · {count("todo")} 未开始 · {skipped} 不适用（不计入进度）</p>
            {next && <p className="text-sm">下一步：<a className="font-medium text-pine underline" href={`#stage-${next.id}`}>{next.title}</a></p>}
          </div>
          <div className="flex flex-wrap gap-2" role="group" aria-label="筛选步骤">
            {([["all","全部"],["open","待处理"],["done","已完成"],["skip","不适用"]] as const).map(([id, label]) => (
              <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}
                className={`min-h-11 rounded-full border border-pine/30 px-3 text-sm ${filter === id ? "bg-pine text-white" : "bg-white text-pine"}`}>{label}</button>
            ))}
          </div>
          {!filtered.length && <p className="py-2 text-sm">这个筛选下没有步骤。</p>}
          <ul className="space-y-2">
            {filtered.map((stage) => (
              <li key={stage.id} className="grid gap-2 rounded-xl bg-white/80 p-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
                <div className="min-w-0">
                  <a href={`#stage-${stage.id}`} className="text-sm font-semibold leading-6 underline-offset-4 hover:underline">{stage.title}</a>
                  {entries[stage.id] && <p className="mt-1 text-xs text-ink/70">更新于 {new Date(entries[stage.id].updated_at).toLocaleString("zh-CN", { dateStyle: "short", timeStyle: "short" })}</p>}
                </div>
                <select aria-label={`${stage.title}的状态`} value={state(stage.id)} disabled={pending !== null}
                  onChange={(e) => void change(stage, e.target.value as State)}
                  className="min-h-11 w-full rounded-lg border border-ink/25 bg-white px-3 text-base sm:w-auto">
                  {statusValues.map((status) => <option key={status} value={status}>{labels[status]}</option>)}
                </select>
              </li>
            ))}
          </ul>
        </>
      )}
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      <p aria-live="polite" className="text-sm text-pine">{pending && pending !== "open" ? "正在保存…" : notice}</p>
    </section>
  );
}
