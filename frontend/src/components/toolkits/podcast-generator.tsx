"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import { postJson } from "@/lib/toolkit-jobs";
import type { ToolkitLibrary } from "@/lib/toolkit-library";
import { JobPanel } from "@/components/toolkits/job-panel";
import { isYoutubeVideoUrl } from "@/lib/youtube-url";

interface Voice {
  voice_id: string;
  name: string;
  gender: "female" | "male" | "mine";
}

interface Props {
  library: ToolkitLibrary;
}

export function PodcastGenerator({ library }: Props) {
  const [url, setUrl] = useState("");
  const [digestMins, setDigestMins] = useState<5 | 10>(5);
  const [format, setFormat] = useState<"single" | "dialogue">("single");
  const [voiceId, setVoiceId] = useState("random");
  const [voices, setVoices] = useState<Voice[]>([]);
  const { sending, error, submit } = library.form;

  useEffect(() => {
    fetch(`${API_BASE}/podcast/voices`)
      .then((r) => (r.ok ? r.json() : []))
      .then((data: Voice[]) => setVoices(data))
      .catch(() => setVoices([]));
  }, []);

  const myVoices = voices.filter((v) => v.gender === "mine");
  const femaleVoices = voices.filter((v) => v.gender === "female");
  const maleVoices = voices.filter((v) => v.gender === "male");

  const isBusy = sending !== null;
  const valid = isYoutubeVideoUrl(url);

  function handleGenerate() {
    if (!valid || isBusy) return;
    void submit(async () => {
      const job = await postJson("/podcast/generate", {
        youtube_url: url,
        digest_length_mins: digestMins,
        format,
        ...(format === "single" ? { voice_id: voiceId } : {}),
      });
      setUrl("");
      return job;
    });
  }

  return (
    <div className="space-y-5">
      <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">
        生成新一期 Generate
      </span>

      {/* URL input */}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">YouTube URL</label>
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://youtube.com/watch?v=... · /shorts/..."
          disabled={isBusy}
          className={`w-full rounded-xl border px-3 py-2.5 text-sm bg-white text-ink placeholder:text-ink/30 outline-none transition-colors ${
            url && !valid
              ? "border-red-400 focus:border-red-500"
              : "border-ink/15 focus:border-[#d9531e]"
          } disabled:opacity-40`}
        />
        {url && !valid && (
          <p className="text-[11px] text-red-500">请输入有效的 YouTube 链接</p>
        )}
      </div>

      {/* Digest length */}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">长度</label>
        <div className="flex gap-2">
          {([5, 10] as const).map((mins) => (
            <button
              key={mins}
              onClick={() => setDigestMins(mins)}
              disabled={isBusy}
              className={`flex-1 rounded-xl py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
                digestMins === mins
                  ? "bg-[#d9531e]/15 text-[#d9531e] border border-[#d9531e]/40"
                  : "bg-white text-ink/50 border border-ink/15 hover:border-ink/30"
              }`}
            >
              约 {mins} 分钟
            </button>
          ))}
        </div>
      </div>

      {/* Format */}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">形式</label>
        <div className="flex gap-2">
          {(["single", "dialogue"] as const).map((fmt) => (
            <button
              key={fmt}
              onClick={() => setFormat(fmt)}
              disabled={isBusy}
              className={`flex-1 rounded-xl py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
                format === fmt
                  ? "bg-[#d9531e]/15 text-[#d9531e] border border-[#d9531e]/40"
                  : "bg-white text-ink/50 border border-ink/15 hover:border-ink/30"
              }`}
            >
              {fmt === "single" ? "单人叙述" : "双人对话"}
            </button>
          ))}
        </div>
        <p className="text-[11px] text-ink/40">
          {format === "dialogue"
            ? "一女一男两位主持人聊视频内容"
            : "一位主持人讲完整期"}
        </p>
      </div>

      {/* Voice selector — single only */}
      {format === "single" && (
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-ink/60">嗓音 Voice</label>
          <select
            value={voiceId}
            onChange={(e) => setVoiceId(e.target.value)}
            disabled={isBusy}
            className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-sm text-ink outline-none transition-colors focus:border-[#d9531e] disabled:opacity-40"
          >
            <option value="random">🎲 随机 Random</option>
            {myVoices.length > 0 && (
              <optgroup label="我的声音">
                {myVoices.map((v) => (
                  <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
                ))}
              </optgroup>
            )}
            {femaleVoices.length > 0 && (
              <optgroup label="女声 Female">
                {femaleVoices.map((v) => (
                  <option key={v.voice_id} value={v.voice_id}>
                    {v.name}
                  </option>
                ))}
              </optgroup>
            )}
            {maleVoices.length > 0 && (
              <optgroup label="男声 Male">
                {maleVoices.map((v) => (
                  <option key={v.voice_id} value={v.voice_id}>
                    {v.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </div>
      )}

      <button
        onClick={handleGenerate}
        disabled={!valid || isBusy}
        className="w-full rounded-xl bg-[#d9531e] py-3 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-30"
      >
        {sending ?? (
          <>
            <span aria-hidden="true">🎙</span> 生成播客 Podcast
          </>
        )}
      </button>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

      <JobPanel library={library} />
    </div>
  );
}
