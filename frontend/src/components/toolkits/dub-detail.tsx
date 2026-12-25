"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { API_BASE } from "@/lib/api";
import { noticeSignOut } from "@/lib/toolkit-jobs";
import type { Dub } from "./dub-generator";
import { DubPlayer, fmtDate, fmtDur, fmtLeft } from "./dub-list";

type State = "loading" | "missing" | "error" | Dub;

/** One dubbed video on its own page. */
export function DubDetail({ id }: { id: string }) {
  const [state, setState] = useState<State>("loading");

  const load = useCallback(async () => {
    setState("loading");
    try {
      const response = await fetch(`${API_BASE}/dub/${encodeURIComponent(id)}`, { cache: "no-store" });
      noticeSignOut(response.status);
      if (response.status === 404 || response.status === 422) return setState("missing"); // 422: not a number
      if (!response.ok) throw new Error(String(response.status));
      setState(await response.json());
    } catch {
      setState("error");
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  const title = typeof state === "object" ? state.title : null;
  useEffect(() => {
    if (title) document.title = `${title} · 中文配音`;
  }, [title]);

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link href="/toolkits/dub" className="inline-flex items-center gap-1 text-xs text-ink/40 transition-colors hover:text-ember">
        ← 全部配音
      </Link>
      <div className="rounded-[28px] border border-ink/10 bg-white/85 p-5 shadow-panel lg:p-6">
        {state === "loading" && <p role="status" className="text-sm text-ink/50">加载中</p>}
        {state === "missing" && (
          <>
            <h1 className="font-display text-xl text-ink">没有这个视频</h1>
            <p className="mt-1 text-sm text-ink/60">可能已经删除。配音视频只保留 90 天。</p>
          </>
        )}
        {state === "error" && (
          <div role="alert">
            <p className="text-sm text-red-600">加载失败，请过一会儿再试。</p>
            <button onClick={() => void load()} className="py-2 text-sm font-semibold text-[#b9472f] underline">重试</button>
          </div>
        )}
        {typeof state === "object" && (
          <>
            <h1 className="break-words font-display text-xl leading-snug text-ink lg:text-2xl">{state.title}</h1>
            <p className="mb-4 mt-1 flex flex-wrap gap-x-3 text-xs text-ink/50">
              <span>{fmtDur(state.duration_secs)}</span>
              <span>{fmtDate(state.created_at)}</span>
              <span>{fmtLeft(state.days_left)}</span>
              {state.youtube_url && (
                <a href={state.youtube_url} target="_blank" rel="noreferrer" className="underline hover:text-ink">原视频</a>
              )}
            </p>
            <DubPlayer d={state} />
          </>
        )}
      </div>
    </div>
  );
}
