"use client";

import { useState } from "react";
import type { ChapterSource } from "./chapter-lookup";
import ReadingEvidenceCard from "./reading-evidence-card";

export default function ReadingComparisonPanel({ choices, label, version, initialSecond }: {
  choices: readonly ChapterSource[];
  label: (entry: ChapterSource) => string;
  version: string;
  initialSecond?: string;
}) {
  const [secondId, setSecondId] = useState(
    choices.find(({id}) => id === initialSecond)?.id ?? "",
  );
  const second = choices.find(({ id }) => id === secondId);
  if (!choices.length) return null;
  return (
    <details open={second && initialSecond ? true : undefined} className="space-y-3 border-t border-[#d5e1d1] pt-3">
      <summary className="min-h-11 cursor-pointer py-3 text-sm font-semibold text-[#304a2c]">对照同书的另一段</summary>
      <p className="text-xs leading-5 text-ink/70">两段分别保留篇章、底本和出处。不合并数字，也不判断哪段更权威。</p>
      <label htmlFor="yang-comparison" className="block text-sm font-semibold text-ink">选择第二段原文</label>
      <select id="yang-comparison" value={second?.id ?? ""} onChange={(event) => setSecondId(event.target.value)}
        className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3 text-sm">
        <option value="">暂不选择</option>
        {choices.map((entry) => <option key={entry.id} value={entry.id}>{label(entry)}</option>)}
      </select>
      {second && <ReadingEvidenceCard key={version + ":" + second.id} entry={second} version={version}
        regionLabel="对照选录的原文与出处" heading="第二段原文" />}
    </details>
  );
}
