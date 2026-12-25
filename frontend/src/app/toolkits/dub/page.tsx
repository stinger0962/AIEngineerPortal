"use client";

import Link from "next/link";
import { Languages } from "lucide-react";
import { DubGenerator, type Dub } from "@/components/toolkits/dub-generator";
import { DubList } from "@/components/toolkits/dub-list";
import { MobileTabs } from "@/components/toolkits/mobile-tabs";
import { OwnerOnly } from "@/components/toolkits/owner-gate";
import { FORM_ID, useToolkitLibrary } from "@/lib/toolkit-library";

export default function DubPage() {
  const library = useToolkitLibrary<Dub>("dub", "/dub/list");
  const { items, loadError, mobileTab, removeItem } = library;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/toolkits" className="text-xs text-ink/40 hover:text-ember transition-colors mb-2 inline-flex items-center gap-1">
          ← 蒸馏所
        </Link>
        <div className="flex items-center gap-3 mt-1">
          <div className="flex-shrink-0 w-11 h-11 rounded-[14px] bg-gradient-to-br from-[#d2694a] via-[#b9472f] to-[#97351f] text-white flex items-center justify-center shadow-[0_6px_16px_-6px_rgba(185,71,47,0.6)]">
            <Languages className="w-6 h-6" strokeWidth={2} />
          </div>
          <div>
            <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ember">蒸馏所 · Distill</span>
            <h1 className="font-display text-2xl text-ink leading-tight">配 <span className="text-ink/40 text-lg font-medium">Dub</span></h1>
          </div>
        </div>
        <p className="text-ink/55 text-sm mt-2">把外语视频配成中文旁白，原声压低做背景。</p>
      </div>

      <MobileTabs library={library} generateLabel="配音" listLabel="我的视频" accent="text-[#b9472f]" />

      <div className="grid grid-cols-1 lg:grid-cols-[2fr_3fr] rounded-[28px] border border-ink/10 bg-white/85 shadow-panel overflow-hidden lg:min-h-[600px]">
        <div id={FORM_ID} className={`${mobileTab === "generate" ? "block" : "hidden"} lg:block relative overflow-hidden border-b lg:border-b-0 lg:border-r border-ink/10 bg-sand/20 p-5 lg:p-6`}>
          <Languages className="pointer-events-none absolute -right-6 -bottom-7 w-36 h-36 text-[#b9472f] opacity-[0.05]" strokeWidth={1.5} />
          <div className="relative z-10">
            <OwnerOnly>
              <DubGenerator library={library} />
            </OwnerOnly>
          </div>
        </div>

        <div className={`${mobileTab === "library" ? "block" : "hidden"} lg:block p-5 lg:p-6`}>
          <div className="flex items-baseline gap-2 mb-4 lg:mb-5">
            <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">My Dubs</span>
            {items.length > 0 && (
              <span className="text-[10px] text-ink/30">{items.length} {items.length === 1 ? "video" : "videos"}</span>
            )}
          </div>
          <DubList items={items} loadError={loadError} onDelete={removeItem} />
        </div>
      </div>
    </div>
  );
}
