"use client";

import { useState } from "react";
import { postJson } from "@/lib/toolkit-jobs";
import type { ToolkitLibrary } from "@/lib/toolkit-library";
import { JobPanel } from "@/components/toolkits/job-panel";
import { isYoutubeVideoUrl } from "@/lib/youtube-url";

interface Props {
  library: ToolkitLibrary;
}

type SourceType = "text" | "web" | "youtube";

export function SummaryGenerator({ library }: Props) {
  const [sourceType, setSourceType] = useState<SourceType>("text");
  const [value, setValue] = useState("");
  const [outputType, setOutputType] = useState<"summary" | "mindmap">("summary");
  const { sending, error, submit } = library.form;
  const isBusy = sending !== null;
  const badLink = sourceType === "youtube" && value.trim() !== "" && !isYoutubeVideoUrl(value);
  const valid = value.trim() !== "" && !badLink;

  function handleGenerate() {
    if (!valid || isBusy) return;
    void submit(async () => {
      const job = await postJson("/summary/generate", { source_type: sourceType, value, output_type: outputType });
      setValue("");
      return job;
    });
  }

  return (
    <div className="space-y-5">
      <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">
        生成摘要 Generate
      </span>

      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">输出</label>
        <div className="flex gap-2">
          {([["summary", "摘要"], ["mindmap", "思维导图"]] as const).map(([val, label]) => (
            <button
              key={val}
              onClick={() => setOutputType(val)}
              disabled={isBusy}
              className={`flex-1 rounded-xl py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
                outputType === val
                  ? "bg-[#c0892e]/15 text-[#c0892e] border border-[#c0892e]/40"
                  : "bg-white text-ink/50 border border-ink/15 hover:border-ink/30"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">来源</label>
        <div className="flex gap-2">
          {(["text", "web", "youtube"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setSourceType(t)}
              disabled={isBusy}
              className={`flex-1 rounded-xl py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
                sourceType === t
                  ? "bg-[#c0892e]/15 text-[#c0892e] border border-[#c0892e]/40"
                  : "bg-white text-ink/50 border border-ink/15 hover:border-ink/30"
              }`}
            >
              {t === "text" ? "文本" : t === "web" ? "网页" : "YouTube"}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-1.5">
        {sourceType === "text" ? (
          <textarea
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="粘贴要总结的文本..."
            disabled={isBusy}
            rows={8}
            className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-sm text-ink placeholder:text-ink/30 outline-none transition-colors focus:border-[#c0892e] disabled:opacity-40 resize-none"
          />
        ) : (
          <input
            type="url"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={sourceType === "web" ? "https://example.com/article" : "https://youtube.com/watch?v=..."}
            disabled={isBusy}
            className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-sm text-ink placeholder:text-ink/30 outline-none transition-colors focus:border-[#c0892e] disabled:opacity-40"
          />
        )}
        {badLink && <p className="text-[11px] text-red-500">请输入有效的 YouTube 链接</p>}
      </div>

      <button
        onClick={handleGenerate}
        disabled={!valid || isBusy}
        className="w-full rounded-xl bg-[#c0892e] py-3 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-30"
      >
        {sending ?? (
          <>
            <span aria-hidden="true">📝</span> {outputType === "mindmap" ? "生成思维导图" : "生成摘要"}
          </>
        )}
      </button>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

      <JobPanel library={library} />
    </div>
  );
}
