"use client";

import { useEffect, useState } from "react";

const labels = { todo: "未开始", doing: "进行中", done: "已完成", skip: "不适用" } as const;
type State = keyof typeof labels;
type Stage = { id: string; title: string };
type Entry = { status: State; updatedAt: string };
type Archive = Record<string, Entry>;
type Filter = "all" | "open" | "done" | "skip";

const archiveKey = "portal-phd-graduation-progress-v1";
const statusValues = Object.keys(labels) as State[];

function readArchive(raw: string | null, stages: Stage[]): Archive {
  if (!raw) return {};
  const data: unknown = JSON.parse(raw);
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Invalid progress archive");
  const archive: Archive = {};
  for (const { id } of stages) {
    const row: unknown = (data as Record<string, unknown>)[id];
    if (!row || typeof row !== "object") continue;
    const { status, updatedAt } = row as Record<string, unknown>;
    if (typeof status === "string" && statusValues.includes(status as State) &&
        typeof updatedAt === "string" && Number.isFinite(Date.parse(updatedAt))) {
      archive[id] = { status: status as State, updatedAt };
    }
  }
  return archive;
}

export function ProgressTracker({ stages }: { stages: Stage[] }) {
  const [entries, setEntries] = useState<Archive>({});
  const [ready, setReady] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    function refresh() {
      try {
        setEntries(readArchive(window.localStorage.getItem(archiveKey), stages));
        setError("");
      } catch {
        setError("无法读取此浏览器的进度。检查浏览器是否允许保存网站数据。");
      } finally {
        setReady(true);
      }
    }
    refresh();
    function sync(event: StorageEvent) {
      if (event.key === archiveKey || event.key === null) refresh();
    }
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [stages]);

  function change(stage: Stage, status: State) {
    if (!ready || !statusValues.includes(status)) return;
    try {
      const storage = window.localStorage;
      const latest = readArchive(storage.getItem(archiveKey), stages);
      if ((latest[stage.id]?.status ?? "todo") === status) return;
      const next = { ...latest, [stage.id]: { status, updatedAt: new Date().toISOString() } };
      storage.setItem(archiveKey, JSON.stringify(next));
      setEntries(next);
      setError("");
      setNotice(`已存到此浏览器：「${stage.title}」标为${labels[status]}。`);
    } catch {
      setError("没能保存这次修改，之前的进度没有被覆盖。请检查浏览器的网站数据设置后重试。");
      setNotice("");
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
        <p className="text-xs font-semibold tracking-widest text-pine">行动清单</p>
        <h2 className="font-display text-2xl font-semibold">执行进度</h2>
        <p className="text-sm leading-7 text-ink/80">自动保存到当前浏览器，不上传。换设备、换浏览器或清除网站数据，进度不会保留。</p>
      </header>
      {!ready ? <p className="text-sm" role="status">正在读取此浏览器的进度…</p> : (
        <>
          <div className="space-y-3 rounded-2xl bg-white/80 p-4">
            <p className="font-semibold">{available === 0 ? "无适用步骤" : `${done} / ${available} 个适用步骤已完成`}</p>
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
                  {entries[stage.id] && <p className="mt-1 text-xs text-ink/70">更新于 {new Date(entries[stage.id].updatedAt).toLocaleString("zh-CN", { dateStyle: "short", timeStyle: "short" })}</p>}
                </div>
                <select aria-label={`${stage.title}的状态`} value={state(stage.id)}
                  onChange={(e) => change(stage, e.target.value as State)}
                  className="min-h-11 w-full rounded-lg border border-ink/25 bg-white px-3 text-base sm:w-auto">
                  {statusValues.map((status) => <option key={status} value={status}>{labels[status]}</option>)}
                </select>
              </li>
            ))}
          </ul>
        </>
      )}
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      <p aria-live="polite" className="text-sm text-pine">{notice}</p>
    </section>
  );
}
