"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";
import { ensureOwner, forgetSignIn, useSignedIn } from "@/lib/owner";

/** A background run of a 造 tool. Mirrors to_out() in backend/app/services/toolkit_jobs.py. */
export interface ToolkitJob {
  id: number;
  tool: string;
  status: "queued" | "running" | "review" | "done" | "failed" | "cancelled";
  stage: string;
  message: string;
  progress_done: number | null;
  progress_total: number | null;
  source: string;
  cancel_requested: boolean;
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

/** Every change goes through here (or postForm), so the passcode is asked for in one place. */
export async function send<T>(method: "POST" | "DELETE", path: string, body?: unknown): Promise<T> {
  const request = async () => {
    await ensureOwner();
    try {
      return await fetch(`${API_BASE}${path}`, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body ?? {}),
      });
    } catch {
      throw new Error("网络断了，请检查后再试。");
    }
  };
  let response = await request();
  if (response.status === 401) { // signed in too long ago, or the passcode was changed
    forgetSignIn();
    response = await request();
  }
  if (!response.ok) throw new Error(errorText(response.status, await response.text()));
  return response.status === 204 ? (undefined as T) : response.json();
}

export function postJson(path: string, body?: unknown): Promise<ToolkitJob> {
  return send<ToolkitJob>("POST", path, body);
}

/** Upload with progress, which fetch() cannot report. */
export async function postForm(path: string, form: FormData, onProgress: (percent: number) => void): Promise<ToolkitJob> {
  forgetSignIn(); // make sure before a long upload, not after it
  await ensureOwner();
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}${path}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      return xhr.status >= 200 && xhr.status < 300
        ? resolve(JSON.parse(xhr.responseText))
        : reject(new Error(errorText(xhr.status, xhr.responseText)));
    };
    xhr.onerror = () => reject(new Error("上传中断了，请检查网络后再试。"));
    xhr.send(form);
  });
}

/**
 * Follows a tool's background jobs. The work runs on the server, so this only
 * watches: closing the page or locking the phone changes nothing, and coming back
 * picks the progress up again.
 *
 * `onFinished` reloads the finished items; it gets the jobs that are still there. It must reject when that fails, so it is
 * tried again: a finished video must not stay invisible because of one lost request.
 */
export function useToolkitJobs(tool: string, onFinished: (left: ToolkitJob[]) => Promise<unknown>) {
  const [jobs, setJobs] = useState<ToolkitJob[]>([]);
  const [failures, setFailures] = useState(0);
  const [actionError, setActionError] = useState("");
  const watching = useRef<Set<number>>(new Set());
  const reloadDue = useRef(false);
  const started = useRef(0);
  const applied = useRef(0);
  const finished = useRef(onFinished);
  finished.current = onFinished;

  const refresh = useCallback(async () => {
    const turn = ++started.current;
    try {
      const response = await fetch(`${API_BASE}/toolkit-jobs?tool=${tool}`, { cache: "no-store" });
      if (!response.ok) throw new Error(String(response.status));
      const next: ToolkitJob[] = await response.json();
      if (turn < applied.current) return; // a slow old answer; a newer one is already shown
      applied.current = turn;
      const active = new Set(next.filter(isActive).map((j) => j.id));
      if ([...watching.current].some((id) => !active.has(id))) reloadDue.current = true;
      watching.current = active;
      setJobs(next);
      if (reloadDue.current) {
        await finished.current(next);
        reloadDue.current = false;
      }
      setFailures(0);
    } catch {
      setFailures((n) => n + 1);
    }
  }, [tool]);

  useEffect(() => {
    void refresh();
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);

  // Keep asking while something runs, and after a failure until the server answers.
  const polling = jobs.some(isActive) || failures > 0;
  useEffect(() => {
    if (!polling) return;
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [polling, refresh]);

  useSignedIn(refresh);

  /** Show a job the API just returned, without waiting for the next poll. */
  const track = useCallback((job: ToolkitJob) => {
    setActionError("");
    applied.current = ++started.current;
    watching.current.add(job.id);
    setJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]);
  }, []);

  /** cancel stops a job, or puts a failed one away; retry continues a failed one. */
  const act = useCallback(
    async (id: number, action: "cancel" | "retry") => {
      setActionError("");
      try {
        await postJson(`/toolkit-jobs/${id}/${action}`);
      } catch (err) {
        setActionError(err instanceof Error ? err.message : "没有成功，请再试一次。");
      }
      await refresh();
    },
    [refresh],
  );

  return { jobs, offline: failures >= 3, actionError, refresh, track, act };
}

export type ToolkitJobs = ReturnType<typeof useToolkitJobs>;

/** One submit at a time: its progress text while sending, or why it failed. */
export function useSubmit({ track, refresh }: ToolkitJobs) {
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const submit = useCallback(
    async (send: (say: (text: string) => void) => Promise<ToolkitJob>) => {
      setError("");
      setSending("提交中");
      try {
        track(await send(setSending));
      } catch (err) {
        void refresh(); // the job may have been queued even though the answer was lost
        setError(err instanceof Error ? err.message : "提交失败，请再试一次。");
      } finally {
        setSending(null);
      }
    },
    [track, refresh],
  );
  return { sending, error, submit };
}
