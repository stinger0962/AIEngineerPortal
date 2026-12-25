"use client";

import type { ReactNode } from "react";
import { isActive, type ToolkitJob } from "@/lib/toolkit-jobs";
import { JOBS_ID, type ToolkitLibrary } from "@/lib/toolkit-library";

function Progress({ job }: { job: ToolkitJob }) {
  if (!job.progress_total) return null;
  const percent = Math.round(((job.progress_done ?? 0) / job.progress_total) * 100);
  return (
    <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink/10">
      <div className="h-full rounded-full bg-[#c2502f] transition-[width] duration-500" style={{ width: `${percent}%` }} />
    </div>
  );
}

function ActiveJob({ job, onCancel }: { job: ToolkitJob; onCancel: () => void }) {
  return (
    <div className="rounded-xl border border-[#ecc2b5] bg-[#fbeee9] px-4 py-3">
      <div className="flex items-center gap-2">
        {job.status === "running" && (
          <svg aria-hidden="true" className="h-4 w-4 flex-shrink-0 animate-spin text-[#c2502f]" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
          </svg>
        )}
        <span role="status" className="min-w-0 flex-1 text-sm text-[#b9472f]">{job.cancel_requested ? "正在取消" : job.message || "准备中"}</span>
        {!job.cancel_requested && (
          <button onClick={onCancel} className="-my-2 flex-shrink-0 px-2 py-3 text-xs text-ink/50 underline hover:text-ink">
            取消
          </button>
        )}
      </div>
      <Progress job={job} />
      <p className="mt-1.5 truncate text-[11px] text-ink/50">{job.source}</p>
    </div>
  );
}

function FailedJob({ job, onRetry, onDismiss }: { job: ToolkitJob; onRetry: () => void; onDismiss: () => void }) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3">
      <p className="text-sm text-red-700">{job.error}</p>
      <p className="mt-1 truncate text-[11px] text-ink/50">{job.source}</p>
      <div className="mt-1 flex gap-4 text-xs">
        <button onClick={onRetry} className="py-2 font-semibold text-red-700 underline">重试</button>
        <button onClick={onDismiss} className="py-2 text-ink/50 underline">关闭</button>
      </div>
      {job.detail && (
        <details className="text-[11px] text-ink/50">
          <summary className="cursor-pointer py-1">技术细节</summary>
          <p className="break-all">{job.detail}</p>
        </details>
      )}
    </div>
  );
}

/** Everything the tool is working on, plus what waits for the user: failed jobs to
 *  retry, and paused ones, which the tool itself renders with `review`. */
export function JobPanel({ library, review }: { library: ToolkitLibrary; review?: (job: ToolkitJob) => ReactNode }) {
  const { jobs: { jobs, offline, actionError, act }, hasNew, showList } = library;
  const working = jobs.some(isActive);
  return (
    <div id={JOBS_ID} className="space-y-2">
      {hasNew && (
        <button onClick={showList} className="flex w-full items-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-left text-sm text-emerald-900 lg:hidden">
          <span className="flex-1">做好了，已经放进列表</span>
          <span className="text-xs underline">去看看</span>
        </button>
      )}
      {jobs.map((job) =>
        isActive(job) ? (
          <ActiveJob key={job.id} job={job} onCancel={() => void act(job.id, "cancel")} />
        ) : job.status === "review" ? (
          <div key={job.id}>{review?.(job)}</div>
        ) : (
          <FailedJob key={job.id} job={job} onRetry={() => void act(job.id, "retry")} onDismiss={() => void act(job.id, "cancel")} />
        ),
      )}
      {actionError && jobs.length > 0 && <p role="alert" className="text-sm text-red-600">{actionError}</p>}
      {!working && offline && <p className="text-[11px] text-ink/50">连不上服务器，正在重试。</p>}
      {working && (
        <p className="text-[11px] text-ink/50">
          {offline ? "连不上服务器，正在重试。任务不受影响。" : "可以关掉页面，做完会出现在列表里。"}
        </p>
      )}
    </div>
  );
}
