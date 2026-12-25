"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";

/** A background run of a 造 tool. Mirrors to_out() in backend/app/services/toolkit_jobs.py. */
export interface ToolkitJob {
  id: number;
  tool: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  stage: string;
  message: string;
  progress_done: number | null;
  progress_total: number | null;
  source: string;
  result_id: number | null;
  error: string | null;
  detail: string | null;
}

const POLL_MS = 3000;

export function isActive(job: ToolkitJob): boolean {
  return job.status === "queued" || job.status === "running";
}

/** The API's own message when it sent one, otherwise something a person can act on. */
function errorText(status: number, body: string): string {
  try {
    const detail = JSON.parse(body).detail;
    if (typeof detail === "string") return detail;
  } catch {
    // not JSON — an error page from the proxy in front of the API
  }
  if (status === 413) return "文件太大，请换更小的文件。";
  if (status >= 500) return "服务器正在更新或暂时没响应，请过一分钟再试。";
  return "提交失败，请再试一次。";
}

export async function postJson(path: string, body: unknown): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("网络断了，请检查后再试。");
  }
  if (!response.ok) throw new Error(errorText(response.status, await response.text()));
}

/** Upload with progress, which fetch() cannot report. */
export function postForm(path: string, form: FormData, onProgress: (percent: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}${path}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error(errorText(xhr.status, xhr.responseText)));
    xhr.onerror = () => reject(new Error("上传中断了，请检查网络后再试。"));
    xhr.send(form);
  });
}

function dismissedKey(tool: string): string {
  return `toolkit-dismissed-${tool}`;
}

/**
 * Follows a tool's background jobs. The work runs on the server, so this only
 * watches: closing the page or locking the phone changes nothing, and coming back
 * picks the progress up again.
 */
export function useToolkitJobs(tool: string, onFinished: () => void) {
  const [jobs, setJobs] = useState<ToolkitJob[]>([]);
  const [offline, setOffline] = useState(false);
  const watching = useRef<Set<number>>(new Set());
  const failures = useRef(0);
  const finished = useRef(onFinished);
  finished.current = onFinished;

  const refresh = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/toolkit-jobs?tool=${tool}`, { cache: "no-store" });
      if (!response.ok) throw new Error(String(response.status));
      const next: ToolkitJob[] = await response.json();
      failures.current = 0;
      setOffline(false);
      const active = new Set(next.filter(isActive).map((j) => j.id));
      const ended = [...watching.current].some((id) => !active.has(id));
      watching.current = active;
      setJobs(next);
      if (ended) finished.current();
    } catch {
      // One missed poll is normal on a phone; only mention it when it persists.
      failures.current += 1;
      if (failures.current >= 3) setOffline(true);
    }
  }, [tool]);

  const anyActive = jobs.some(isActive);
  useEffect(() => {
    void refresh();
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);
  useEffect(() => {
    if (!anyActive) return;
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [anyActive, refresh]);

  const act = useCallback(
    async (id: number, action: "cancel" | "retry") => {
      await fetch(`${API_BASE}/toolkit-jobs/${id}/${action}`, { method: "POST" }).catch(() => undefined);
      await refresh();
    },
    [refresh],
  );

  // A failure stays visible across visits until it is retried or put away.
  const [dismissed, setDismissed] = useState(0);
  useEffect(() => {
    try {
      setDismissed(Number(localStorage.getItem(dismissedKey(tool))) || 0);
    } catch {
      // private mode: the failure just shows again next time
    }
  }, [tool]);
  const dismiss = useCallback(
    (id: number) => {
      setDismissed(id);
      try {
        localStorage.setItem(dismissedKey(tool), String(id));
      } catch {
        // see above
      }
    },
    [tool],
  );

  const visible = jobs.filter((j) => isActive(j) || (j.status === "failed" && j.id > dismissed));
  return { jobs: visible, offline, refresh, act, dismiss };
}

export type ToolkitJobs = ReturnType<typeof useToolkitJobs>;
