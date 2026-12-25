"use client";

import { useState } from "react";
import { postJson } from "@/lib/toolkit-jobs";
import type { ToolkitLibrary } from "@/lib/toolkit-library";
import { JobPanel } from "@/components/toolkits/job-panel";
import { isYoutubeVideoUrl } from "@/lib/youtube-url";

export interface Transcript {
  id: number;
  youtube_url: string;
  title: string;
  transcript: string;
  char_count: number;
  /** null for rows made before transcripts were timed */
  paragraphs: { start: number; text: string }[] | null;
  source: "captions" | "audio" | null;
  created_at: string;
}

interface Props {
  library: ToolkitLibrary;
}

// Keep in step with MAX_DURATION_S in backend scribe_service.py.
const MAX_HOURS = 2;

export function ScribeGenerator({ library }: Props) {
  const [url, setUrl] = useState("");
  const { sending, error, submit } = library.form;
  const isBusy = sending !== null;
  const valid = isYoutubeVideoUrl(url);

  function handleGenerate() {
    if (!valid || isBusy) return;
    void submit(async () => {
      const job = await postJson("/scribe/generate", { youtube_url: url });
      setUrl("");
      return job;
    });
  }

  return (
    <div className="space-y-5">
      <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">
        生成文字稿 Transcribe
      </span>

      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">YouTube URL</label>
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://youtube.com/watch?v=... · /shorts/..."
          disabled={isBusy}
          className={`w-full rounded-xl border px-3 py-2.5 text-sm bg-white text-ink placeholder:text-ink/30 outline-none transition-colors ${
            url && !valid ? "border-red-400 focus:border-red-500" : "border-ink/15 focus:border-[#a87a3e]"
          } disabled:opacity-40`}
        />
        {url && !valid && <p className="text-[11px] text-red-500">请输入有效的 YouTube 链接</p>}
        <p className="text-[11px] text-ink/40">有字幕就直接用，很快。没有字幕就听声音转写，最长 {MAX_HOURS} 小时。保留原来的语言。</p>
      </div>

      <button
        onClick={handleGenerate}
        disabled={!valid || isBusy}
        className="w-full rounded-xl bg-[#9a6a34] py-3 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-30"
      >
        {sending ?? (
          <>
            <span aria-hidden="true">🎧</span> 生成文字稿 Transcribe
          </>
        )}
      </button>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

      <JobPanel library={library} />
    </div>
  );
}
