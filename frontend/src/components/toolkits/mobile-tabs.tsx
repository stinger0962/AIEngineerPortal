"use client";

import { useEffect, useState } from "react";
import { List, Sparkles, type LucideIcon } from "lucide-react";
import { isActive, type ToolkitJob } from "@/lib/toolkit-jobs";
import type { ToolkitLibrary } from "@/lib/toolkit-library";

interface Props {
  library: ToolkitLibrary;
  generateLabel: string;
  listLabel: string;
  /** Text colour of the chosen tab, e.g. "text-[#b9472f]". */
  accent: string;
}

function progress(job: ToolkitJob): string {
  if (job.cancel_requested) return "正在取消";
  return job.status === "running" ? `正在做：${job.message || "准备中"}` : job.message || "排队中";
}

/** The phone shows one half of a 造 page at a time. Above it, say what is going on in the
 *  other half or below the form, so nobody waits for a video that has failed. */
export function MobileTabs({ library, generateLabel, listLabel, accent }: Props) {
  const { mobileTab, hasNew, showJobs, showList, showForm, form, jobs: { jobs } } = library;
  const onList = mobileTab === "library";
  const waiting = jobs.filter((job) => !isActive(job)).length;
  const active = jobs.find((job) => job.status === "running") ?? jobs.find(isActive);

  // The form shows its own error; repeat it here only when it came while the list was showing.
  const [seenError, setSeenError] = useState("");
  useEffect(() => {
    if (!onList) setSeenError(form.error);
  }, [onList, form.error]);
  const newError = onList && form.error !== "" && form.error !== seenError;

  let note = "";
  if (newError) note = `没提交成功：${form.error}`;
  else if (onList && form.sending) note = form.sending;
  else if (waiting > 0) note = `有 ${waiting} 个任务等你处理`;
  else if (onList && active) note = progress(active);
  const urgent = newError || (waiting > 0 && !(onList && form.sending));

  function tab(chosen: boolean, label: string, Icon: LucideIcon, onClick: () => void, mark?: string) {
    return (
      <button
        onClick={onClick}
        aria-pressed={chosen}
        className={`flex-1 flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-sm font-semibold transition-colors ${chosen ? `bg-white shadow-sm ${accent}` : "text-ink/50"}`}
      >
        <Icon className="w-4 h-4" strokeWidth={2} /> {label}
        {mark && <span className="rounded-full bg-[#b9472f] px-1.5 py-0.5 text-[10px] leading-none text-white">{mark}</span>}
      </button>
    );
  }

  return (
    <div className="lg:hidden">
      <div className="flex gap-1.5 rounded-2xl bg-ink/5 p-1">
        {tab(!onList, generateLabel, Sparkles, showForm)}
        {tab(onList, listLabel, List, showList, hasNew ? "新" : undefined)}
      </div>
      <div role="status">
        {note && (
          <button
            onClick={newError || (onList && form.sending) ? showForm : showJobs}
            className={`mt-2 flex w-full items-center gap-2 rounded-xl border px-4 py-3 text-left text-sm ${
              urgent ? "border-amber-300 bg-amber-50 text-amber-900" : "border-ink/10 bg-white/70 text-ink/60"
            }`}
          >
            <span className="min-w-0 flex-1">{note}</span>
            <span className="flex-shrink-0 text-xs underline">去看看</span>
          </button>
        )}
      </div>
    </div>
  );
}
