"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import { postJson, useSubmit, type ToolkitJob, type ToolkitJobs } from "@/lib/toolkit-jobs";

interface ScriptLine {
  start: number;
  source: string;
  zh: string;
  limit: number;
}

/** How long a whole number is when read in Chinese: 5000 is 五千, 12 is 十二. */
function syllables(number: string): number {
  if (number.length > 12 || (number.length > 1 && number[0] === "0")) return number.length;
  let count = 0;
  for (let end = number.length, group = 0; end > 0; end -= 4, group++) {
    const digits = number.slice(Math.max(0, end - 4), end);
    const parts = digits.replace(/^0+/, "").match(/[1-9]|0+(?=[1-9])/g) ?? [];
    if (parts.length > 0) {
      count += parts.length + (group > 0 ? 1 : 0) + digits.slice(0, -1).replace(/0/g, "").length;
    }
  }
  if (number.length % 4 === 2 && number[0] === "1") count -= 1;
  return Math.max(count, 1);
}

/** Speaking time in Chinese characters. Mirrors spoken_length() in backend dub_script.py. */
function spokenLength(raw: string): number {
  const text = raw.replace(/(\d),(?=\d{3})/g, "$1");
  const count = (source: string, re: RegExp) => (source.match(re) ?? []).length;
  let total = count(text, /[\u4e00-\u9fff]/g) + 3 * count(text, /%/g);
  for (const [, whole, decimals, year] of text.matchAll(/(\d+)(?:\.(\d+))?(年)?/g)) {
    total += year && whole.length === 4 ? 4 : syllables(whole);
    if (decimals) total += 1 + decimals.length;
  }
  for (const word of text.match(/[A-Za-z]+/g) ?? []) total += Math.max(2, 0.45 * word.length);
  return total + 0.8 * count(text.replace(/(\d)[.:](?=\d)/g, "$1"), /[，。？！：；、,.?!:;]/g);
}

function clock(secs: number): string {
  const s = Math.floor(secs);
  return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`;
}

function draftKey(jobId: number): string {
  return `dub-draft-${jobId}`;
}

/** Edits survive closing the page: reading a long script on a phone gets interrupted. */
function loadDraft(jobId: number, length: number): string[] | null {
  try {
    const saved = JSON.parse(localStorage.getItem(draftKey(jobId)) ?? "null");
    return Array.isArray(saved) && saved.length === length ? saved : null;
  } catch {
    return null;
  }
}

function saveDraft(jobId: number, lines: string[] | null) {
  try {
    if (lines) localStorage.setItem(draftKey(jobId), JSON.stringify(lines));
    else localStorage.removeItem(draftKey(jobId));
  } catch {
    // private mode: edits last until the page is closed
  }
}

/** The Chinese script of a paused job: read it, change it, then pay for the voice. */
export function DubScriptReview({ job, jobs }: { job: ToolkitJob; jobs: ToolkitJobs }) {
  const [open, setOpen] = useState(false);
  const [script, setScript] = useState<ScriptLine[] | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [cost, setCost] = useState(0);
  const [loadError, setLoadError] = useState("");
  const { sending, error, submit } = useSubmit(jobs);

  useEffect(() => {
    if (!open || script) return;
    setLoadError("");
    fetch(`${API_BASE}/dub/jobs/${job.id}/script`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error())))
      .then((data: { lines: ScriptLine[]; estimated_usd: number }) => {
        setScript(data.lines);
        setLines(loadDraft(job.id, data.lines.length) ?? data.lines.map((l) => l.zh));
        setCost(data.estimated_usd);
      })
      .catch(() => {
        setLoadError("稿子没有读出来，请再点一次“看稿”。");
        setOpen(false);
      });
  }, [open, script, job.id]);

  function edit(index: number, text: string) {
    const next = lines.map((line, i) => (i === index ? text : line));
    setLines(next);
    saveDraft(job.id, next);
  }

  function start() {
    void submit(async () => {
      const queued = await postJson(`/dub/jobs/${job.id}/script`, { lines });
      saveDraft(job.id, null);
      return queued;
    });
  }

  function giveUp() {
    if (!confirm("不做了？稿子和改动都会删掉。")) return;
    saveDraft(job.id, null);
    void jobs.act(job.id, "cancel");
  }

  return (
    <div className="rounded-xl border border-[#ecc2b5] bg-white px-4 py-3">
      <p className="text-sm font-semibold text-[#b9472f]">{job.message}</p>
      <p className="mt-1 truncate text-[11px] text-ink/50">{job.source}</p>
      <p className="mt-1 text-[11px] text-ink/50">稿子保留 7 天，过期要重新做。</p>
      {loadError && <p role="alert" className="mt-1 text-sm text-red-600">{loadError}</p>}

      {open && script && (
        <>
          <p className="mt-2 text-[11px] text-ink/50">改好的内容会自动保存。清空一行，那一段就不配音。</p>
          <ol className="mt-2 max-h-[60vh] space-y-3 overflow-y-auto pr-1">
            {script.map((line, i) => {
              const tooLong = spokenLength(lines[i]) > line.limit * 1.15;
              return (
                <li key={i}>
                  <p className="text-[11px] leading-relaxed text-ink/50">
                    <span className="mr-1.5 font-mono">{clock(line.start)}</span>
                    {line.source}
                  </p>
                  <textarea
                    value={lines[i]}
                    onChange={(e) => edit(i, e.target.value)}
                    aria-label={`${clock(line.start)} 的中文`}
                    placeholder={line.zh ? "这一段不配音" : "这一句没译出来，可以自己补上"}
                    rows={Math.max(2, Math.ceil(lines[i].length / 20))}
                    className={`mt-1 w-full resize-none rounded-lg border bg-white px-2.5 py-2 text-sm leading-relaxed text-ink outline-none focus:border-[#c2502f] ${
                      tooLong ? "border-amber-400" : "border-ink/15"
                    }`}
                  />
                  {tooLong && <p className="text-[11px] text-amber-700">偏长，会念得比较赶，最好删到 {line.limit} 字左右。</p>}
                </li>
              );
            })}
          </ol>
        </>
      )}

      <div className="mt-2 flex items-center gap-4 text-xs">
        {!open && (
          <button onClick={() => setOpen(true)} className="py-2 font-semibold text-[#b9472f] underline">看稿</button>
        )}
        {open && script && (
          <button
            onClick={start}
            disabled={sending !== null}
            className="rounded-lg bg-[#b9472f] px-4 py-2.5 font-semibold text-white disabled:opacity-40"
          >
            {sending ?? "开始配音"}
          </button>
        )}
        <button onClick={giveUp} className="py-2 text-ink/50 underline">不做了</button>
        {open && script && <span className="ml-auto text-ink/50">约 ${cost.toFixed(2)}</span>}
      </div>
      {error && <p role="alert" className="mt-1 text-sm text-red-600">{error}</p>}
    </div>
  );
}
