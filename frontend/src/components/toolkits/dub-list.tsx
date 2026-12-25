"use client";

import { useState } from "react";
import Link from "next/link";
import { Languages } from "lucide-react";
import { API_BASE } from "@/lib/api";
import type { Dub, DubNotes } from "./dub-generator";

interface Props {
  items: Dub[];
  loadError?: boolean;
  onDelete: (id: number) => void;
}

export function fmtDur(secs: number | null): string {
  if (secs == null) return "—";
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return `${m}m ${s.toString().padStart(2, "0")}s`;
}

const MISSING_REASON = { translate: "没译出来", voice: "没配上音", end: "超出片尾" } as const;

function clock(secs: number): string {
  return `${Math.floor(secs / 60)}:${(secs % 60).toString().padStart(2, "0")}`;
}

/** Say plainly what is wrong with a dub, so gaps aren't found by surprise. */
function Notes({ notes }: { notes: DubNotes | null }) {
  if (!notes) return null;
  const lines: string[] = [];
  if (notes.missing.length > 0) {
    const where = notes.missing.map((m) => `${clock(m.start)}（${MISSING_REASON[m.reason]}）`).join("、");
    lines.push(`有 ${notes.missing.length} 句缺中文配音：${where}`);
  }
  if (notes.max_lag_s >= 5) lines.push(`有些句子比画面慢，最多慢 ${Math.round(notes.max_lag_s)} 秒。`);
  if (notes.voice_replaced) lines.push("选的嗓音用不了，换成了“电台主持”。");
  if (lines.length === 0) return null;
  return (
    <div className="space-y-1 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900">
      {lines.map((line) => <p key={line}>{line}</p>)}
    </div>
  );
}

export function fmtDate(iso: string): string {
  const d = new Date(iso);
  const diff = new Date().getTime() - d.getTime();
  if (diff < 86400000) return "今天";
  if (diff < 172800000) return "昨天";
  return d.toLocaleDateString("zh-CN", { month: "short", day: "numeric" });
}

export function fmtLeft(days: number): string {
  return days > 0 ? `${days} 天后删除` : "24 小时内删除";
}

const LINK_STYLE =
  "text-xs font-medium px-3 py-1.5 rounded-lg border border-ink/15 text-ink/60 hover:border-[#d2694a] hover:text-[#b9472f] transition-colors";

/** The page of one dub, which can be opened directly and shared. */
function CopyLink({ id }: { id: number }) {
  const [label, setLabel] = useState("复制链接");

  async function copy() {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/toolkits/dub/${id}`);
      setLabel("已复制");
    } catch {
      setLabel("没复制成功");
    }
    setTimeout(() => setLabel("复制链接"), 2000);
  }

  return <button onClick={copy} className={LINK_STYLE}><span role="status">{label}</span></button>;
}

/** The video with everything that belongs to it. Shared by the list and the video's own page. */
export function DubPlayer({ d, linkToPage }: { d: Dub; linkToPage?: boolean }) {
  return (
    <div className="space-y-3">
      <Notes notes={d.notes} />
      <video controls playsInline preload="metadata" className="w-full rounded-xl bg-black" src={`${API_BASE}/dub/${d.id}/video`}>
        {d.has_subtitles && (
          <track kind="subtitles" srcLang="zh" label="中文" src={`${API_BASE}/dub/${d.id}/subtitles?format=vtt`} />
        )}
      </video>
      <div className="flex flex-wrap gap-2">
        {linkToPage && <Link href={`/toolkits/dub/${d.id}`} className={LINK_STYLE}>打开单独页面</Link>}
        <CopyLink id={d.id} />
        <a href={`${API_BASE}/dub/${d.id}/video`} download={`dub-${d.id}.mp4`} className={LINK_STYLE}>
          下载 mp4
        </a>
        {d.has_subtitles && (
          <a href={`${API_BASE}/dub/${d.id}/subtitles`} download={`dub-${d.id}.srt`} className={LINK_STYLE}>
            下载字幕 .srt
          </a>
        )}
      </div>
    </div>
  );
}

function DubCard({ d, onDelete }: { d: Dub; onDelete: (id: number) => void }) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  async function handleDelete(e: React.MouseEvent) {
    e.stopPropagation();
    if (!confirm("删除这个配音视频？文件会从服务器移除。")) return;
    setDeleting(true);
    try {
      const res = await fetch(`${API_BASE}/dub/${d.id}`, { method: "DELETE" });
      if (!res.ok) throw new Error();
      onDelete(d.id);
    } catch {
      setDeleting(false);
    }
  }

  return (
    <div className="rounded-2xl border border-ink/10 bg-white p-4 hover:border-[#dd9a85] hover:shadow-sm transition-all">
      <div className="flex items-start gap-3 cursor-pointer" onClick={() => setOpen((o) => !o)}>
        <div className="flex-shrink-0 w-9 h-9 rounded-xl bg-[#fbeee9] text-[#c2502f] flex items-center justify-center">
          <Languages className="w-[18px] h-[18px]" strokeWidth={2} />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-ink truncate">{d.title}</p>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1 whitespace-nowrap">
            <span className="text-[11px] px-2 py-0.5 rounded-full font-medium bg-[#fbeee9] text-[#c2502f]">中文配音</span>
            <span className="text-[11px] text-ink/20">·</span>
            <span className="text-[11px] text-ink/40">{fmtDur(d.duration_secs)}</span>
            <span className="text-[11px] text-ink/20">·</span>
            <span className="text-[11px] text-ink/40">{fmtDate(d.created_at)}</span>
            {d.days_left <= 14 && <span className="text-[11px] text-amber-700">{fmtLeft(d.days_left)}</span>}
            {d.notes && d.notes.missing.length > 0 && (
              <span className="text-[11px] text-amber-700">缺 {d.notes.missing.length} 句</span>
            )}
          </div>
        </div>
        <button
          onClick={handleDelete}
          disabled={deleting}
          aria-label="删除"
          className="flex items-center justify-center w-10 h-10 rounded-full text-ink/40 hover:text-red-400 hover:bg-red-50 transition-colors text-xl leading-none disabled:opacity-40"
        >
          {deleting ? "…" : "×"}
        </button>
      </div>

      {open && (
        <div className="mt-4 pt-4 border-t border-ink/10">
          <DubPlayer d={d} linkToPage />
        </div>
      )}
    </div>
  );
}

export function DubList({ items, loadError, onDelete }: Props) {
  if (loadError) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3">
        <p className="text-sm text-red-600">加载失败，请过一会儿刷新。</p>
      </div>
    );
  }
  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-center">
        <div className="text-5xl mb-4 opacity-20">🎬</div>
        <p className="text-sm font-medium text-ink/40">还没有配音视频</p>
        <p className="text-xs text-ink/30 mt-1">用左边的生成器配第一个视频</p>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-ink/50">视频保留 90 天，到期自动删除，想留着请先下载。</p>
      {items.map((d) => (
        <DubCard key={d.id} d={d} onDelete={onDelete} />
      ))}
    </div>
  );
}
