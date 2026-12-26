"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import { postForm, postJson } from "@/lib/toolkit-jobs";
import type { ToolkitLibrary } from "@/lib/toolkit-library";
import { DubScriptReview } from "@/components/toolkits/dub-script-review";
import { JobPanel } from "@/components/toolkits/job-panel";
import { isYoutubeVideoUrl } from "@/lib/youtube-url";

export interface Dub {
  id: number;
  youtube_url: string | null;
  title: string;
  voice_id: string;
  duration_secs: number | null;
  notes: DubNotes | null;
  has_subtitles: boolean;
  days_left: number;
  share_token: string | null;
  created_at: string;
}

/** What didn't make it into the video. Mirrors _build_notes() in backend dub_job.py. */
export interface DubNotes {
  missing: { start: number; reason: "translate" | "voice" | "end" }[];
  max_lag_s: number;
  voice_replaced: boolean;
}

interface Voice {
  voice_id: string;
  name: string;
  gender: "female" | "male" | "mine";
}

interface Props {
  library: ToolkitLibrary;
}

// Keep both in step with MAX_DURATION_S and MAX_UPLOAD_BYTES in backend dub_service.py.
const MAX_MINUTES = 30;
const MAX_UPLOAD_MB = 95;

function fmtMB(bytes: number): string {
  return `${(bytes / 1e6).toFixed(1)} MB`;
}

export function DubGenerator({ library }: Props) {
  const [mode, setMode] = useState<"link" | "upload">("link");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [pickerKey, setPickerKey] = useState(0); // a new key empties the browser's file field
  const [voiceId, setVoiceId] = useState("random");
  const [voices, setVoices] = useState<Voice[]>([]);
  const [quality, setQuality] = useState<480 | 720>(480);
  const [review, setReview] = useState(false);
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
  const urlValid = isYoutubeVideoUrl(url);
  const fileTooBig = file != null && file.size > MAX_UPLOAD_MB * 1e6;
  const valid = mode === "link" ? urlValid : file != null && !fileTooBig;

  function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] ?? null;
    setFile(f);
  }

  function handleGenerate() {
    if (!valid || isBusy) return;
    void submit(async (say) => {
      if (mode === "link") {
        const job = await postJson("/dub/generate", { youtube_url: url, voice_id: voiceId, quality, review });
        setUrl("");
        return job;
      } else {
        say("上传中 0%");
        const form = new FormData();
        form.append("file", file as File);
        form.append("voice_id", voiceId);
        form.append("review", String(review));
        const job = await postForm("/dub/generate-upload", form, (percent) =>
          say(percent < 100 ? `上传中 ${percent}%，先别离开页面` : "检查文件中"),
        );
        setFile(null);
        setPickerKey((n) => n + 1);
        return job;
      }
    });
  }

  return (
    <div className="space-y-5">
      <span className="text-xs font-semibold uppercase tracking-[0.28em] text-ink/40">配音 Dub</span>

      {/* 链接 / 上传 toggle */}
      <div className="flex gap-1.5 rounded-2xl bg-ink/5 p-1">
        <button
          onClick={() => setMode("link")}
          disabled={isBusy}
          className={`flex-1 rounded-xl py-2 text-sm font-semibold transition-colors disabled:opacity-40 ${
            mode === "link" ? "bg-white shadow-sm text-[#b9472f]" : "text-ink/50"
          }`}
        >
          🔗 链接
        </button>
        <button
          onClick={() => setMode("upload")}
          disabled={isBusy}
          className={`flex-1 rounded-xl py-2 text-sm font-semibold transition-colors disabled:opacity-40 ${
            mode === "upload" ? "bg-white shadow-sm text-[#b9472f]" : "text-ink/50"
          }`}
        >
          📁 上传
        </button>
      </div>

      {mode === "link" ? (
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-ink/60">YouTube URL（外语视频）</label>
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://youtube.com/watch?v=... · /shorts/..."
            disabled={isBusy}
            className={`w-full rounded-xl border px-3 py-2.5 text-sm bg-white text-ink placeholder:text-ink/30 outline-none transition-colors ${
              url && !urlValid ? "border-red-400 focus:border-red-500" : "border-ink/15 focus:border-[#c2502f]"
            } disabled:opacity-40`}
          />
          {url && !urlValid && <p className="text-[11px] text-red-500">请输入有效的 YouTube 链接</p>}
          <p className="text-[11px] text-ink/40">最长 {MAX_MINUTES} 分钟，Shorts 也可以。原声会压低做背景，中文旁白盖在上面。</p>
        </div>
      ) : (
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-ink/60">本地视频（手机/电脑）</label>
          <input
            key={pickerKey}
            type="file"
            accept="video/*"
            onChange={onPickFile}
            disabled={isBusy}
            className="block w-full text-sm text-ink/70 file:mr-3 file:rounded-lg file:border-0 file:bg-[#b9472f] file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:opacity-90 disabled:opacity-40"
          />
          {file && (
            <p className={`text-[11px] ${fileTooBig ? "text-red-500" : "text-ink/50"}`}>
              {file.name} · {fmtMB(file.size)}
              {fileTooBig && `，超过 ${MAX_UPLOAD_MB} MB 上限，请换更小的文件`}
            </p>
          )}
          <p className="text-[11px] text-ink/40">最大 {MAX_UPLOAD_MB} MB，最长 {MAX_MINUTES} 分钟。原声会压低做背景，中文旁白盖在上面。</p>
        </div>
      )}

      <div className="space-y-1.5">
        <label className="text-xs font-medium text-ink/60">旁白嗓音 Voice</label>
        <select
          value={voiceId}
          onChange={(e) => setVoiceId(e.target.value)}
          disabled={isBusy}
          className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-sm text-ink outline-none transition-colors focus:border-[#c2502f] disabled:opacity-40"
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
                <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
              ))}
            </optgroup>
          )}
          {maleVoices.length > 0 && (
            <optgroup label="男声 Male">
              {maleVoices.map((v) => (
                <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
              ))}
            </optgroup>
          )}
        </select>
      </div>

      {mode === "link" && (
        <fieldset className="space-y-1.5" disabled={isBusy}>
          <legend className="text-xs font-medium text-ink/60">画面</legend>
          <div className="flex gap-2">
            {([[480, "标准 480p"], [720, "清晰 720p"]] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={quality === value}
                onClick={() => setQuality(value)}
                className={`flex-1 rounded-xl border py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
                  quality === value ? "border-[#b9472f]/40 bg-[#b9472f]/10 text-[#b9472f]" : "border-ink/15 bg-white text-ink/50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="text-[11px] text-ink/40">屏幕上字小的教程选 720p，下载会慢一些。</p>
        </fieldset>
      )}

      <label className="flex items-center gap-2.5 py-1 text-sm text-ink/70">
        <input
          type="checkbox"
          checked={review}
          onChange={(e) => setReview(e.target.checked)}
          disabled={isBusy}
          className="h-4 w-4 accent-[#b9472f]"
        />
        先看中文稿，改好再配音
      </label>

      <button
        onClick={handleGenerate}
        disabled={!valid || isBusy}
        className="w-full rounded-xl bg-[#b9472f] py-3 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-30"
      >
        {sending ?? (
          <>
            <span aria-hidden="true">🎬</span> 生成配音视频 Dub
          </>
        )}
      </button>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}

      <JobPanel library={library} review={(job) => <DubScriptReview job={job} jobs={library.jobs} />} />
    </div>
  );
}
