"use client";

import { useState } from "react";
import type { ChapterSource } from "./chapter-lookup";
import { readingCitation } from "./reading-citation";
import { citationHref } from "./source-link";

export default function ReadingEvidenceCard({ entry, version, regionLabel = "当前选录的原文与出处", heading = "原文选录" }: {
  entry: ChapterSource;
  version: string;
  regionLabel?: string;
  heading?: string;
}) {
  const [status, setStatus] = useState<"idle" | "copying" | "copied" | "fallback">("idle");
  const citation = readingCitation(entry, version);
  const copy = async () => {
    setStatus("copying");
    try {
      await navigator.clipboard.writeText(citation);
      setStatus("copied");
    } catch {
      setStatus("fallback");
    }
  };
  return (
    <section aria-label={regionLabel} className="space-y-3 border-t border-[#d5e1d1] pt-3">
      <div className="space-y-1">
        <h2 className="font-semibold text-[#304a2c]">{heading}</h2>
        <blockquote lang="zh-Hant" className="border-l-2 border-[#a7b9a2] pl-3 text-base text-ink">「{entry.excerpt}」</blockquote>
        <p className="text-xs leading-5 text-ink/70">《{entry.title}》 · {entry.chapter}<br />底本：{entry.edition}</p>
      </div>
      <p className="text-xs leading-5 text-ink/70">这段原文只支持核对它写了什么。推算公历年份、判断作者归属或核对全书总数，都需要另外找证据。</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <a href={citationHref(entry)} className="inline-flex min-h-11 items-center text-sm text-[#304a2c] underline underline-offset-4">查看原文出处</a>
        <button type="button" onClick={copy} disabled={status === "copying"}
          className="min-h-11 rounded-xl border border-[#a7b9a2] bg-white px-3 text-sm text-[#304a2c]">复制原文和出处</button>
      </div>
      {entry.holding && (
        <aside aria-label="独立馆藏目录" className="space-y-1 rounded-xl bg-[#f2f6ef] px-3 py-2 text-sm text-ink">
          <p>馆藏目录：{entry.holding.institution} · 索书号 {entry.holding.shelfmark}</p>
          <a href={entry.holding.url} className="inline-flex min-h-11 items-center text-[#304a2c] underline underline-offset-4">查看馆藏记录</a>
          <p className="text-xs leading-5 text-ink/70">索书号来自馆藏记录，不是从古籍原文推出来的。</p>
        </aside>
      )}
      <p role="status" className="text-xs text-[#304a2c]">
        {status === "copied" ? "已复制原文和出处。" : status === "fallback" ? "浏览器未能自动复制，可以手动选取。" : ""}
      </p>
      {status === "fallback" && (
        <textarea aria-label="可手动复制的原文和出处" readOnly value={citation} rows={5}
          onFocus={(event) => event.currentTarget.select()}
          className="w-full rounded-xl border border-[#a7b9a2] p-2 text-base text-ink" />
      )}
    </section>
  );
}
