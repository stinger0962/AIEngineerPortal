"use client";

import Link from "next/link";
import { AudioLines } from "lucide-react";
import { ScribeGenerator, type Transcript } from "@/components/toolkits/scribe-generator";
import { ScribeList } from "@/components/toolkits/scribe-list";
import { MobileTabs } from "@/components/toolkits/mobile-tabs";
import { OwnerOnly } from "@/components/toolkits/owner-gate";
import { FORM_ID, useToolkitLibrary } from "@/lib/toolkit-library";

export default function ScribePage() {
  const library = useToolkitLibrary<Transcript>("scribe", "/scribe/list");
  const { items, loadError, mobileTab, removeItem } = library;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/toolkits" className="text-xs text-ink/40 hover:text-ember transition-colors mb-2 inline-flex items-center gap-1">
          ← 蒸馏所
        </Link>
        <div className="flex items-center gap-3 mt-1">
          <div className="flex-shrink-0 w-11 h-11 rounded-[14px] bg-gradient-to-br from-[#b88a52] via-[#9a6a34] to-[#7a521f] text-white flex items-center justify-center shadow-[0_6px_16px_-6px_rgba(154,106,52,0.6)]">
            <AudioLines className="w-6 h-6" strokeWidth={2} />
          </div>
          <div>
            <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ember">蒸馏所 · Distill</span>
            <h1 className="font-display text-2xl text-ink leading-tight">录 <span className="text-ink/40 text-lg font-medium">Scribe</span></h1>
          </div>
        </div>
        <p className="text-ink/55 text-sm mt-2">把 YouTube 视频变成带时间点的文字稿，可以下载字幕。</p>
      </div>

      <MobileTabs library={library} generateLabel="转写" listLabel="我的文字稿" accent="text-[#9a6a34]" />

      <div className="grid grid-cols-1 lg:grid-cols-[2fr_3fr] rounded-[28px] border border-ink/10 bg-white/85 shadow-panel overflow-hidden lg:min-h-[600px]">
        <div id={FORM_ID} className={`${mobileTab === "generate" ? "block" : "hidden"} lg:block relative overflow-hidden border-b lg:border-b-0 lg:border-r border-ink/10 bg-sand/20 p-5 lg:p-6`}>
          <AudioLines className="pointer-events-none absolute -right-6 -bottom-7 w-36 h-36 text-[#9a6a34] opacity-[0.05]" strokeWidth={1.5} />
          <div className="relative z-10">
            <OwnerOnly>
              <ScribeGenerator library={library} />
            </OwnerOnly>
          </div>
        </div>

        <div className={`${mobileTab === "library" ? "block" : "hidden"} lg:block p-5 lg:p-6`}>
          <div className="flex items-baseline gap-2 mb-4 lg:mb-5">
            <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">My Transcripts</span>
            {items.length > 0 && (
              <span className="text-[10px] text-ink/30">{items.length} {items.length === 1 ? "transcript" : "transcripts"}</span>
            )}
          </div>
          <ScribeList items={items} loadError={loadError} onDelete={removeItem} />
        </div>
      </div>
    </div>
  );
}
