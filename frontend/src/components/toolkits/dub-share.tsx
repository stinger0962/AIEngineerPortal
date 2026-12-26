"use client";

import { useEffect, useState } from "react";
import { send } from "@/lib/toolkit-jobs";

interface Props {
  id: number;
  title: string;
  token: string | null;
  onChange: (token: string | null) => void;
}

const BUTTON = "rounded-lg border border-ink/15 bg-white px-3 py-2 text-xs font-medium text-ink/70 transition-colors hover:border-[#d2694a] hover:text-[#b9472f] disabled:opacity-40";

/** Make, copy and switch off the link that lets others watch one video. */
export function DubShare({ id, title, token, onChange }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [canSend, setCanSend] = useState(false);
  useEffect(() => setCanSend(typeof navigator.share === "function"), []);
  const link = token && typeof window !== "undefined" ? `${window.location.origin}/s/${token}` : "";

  async function change(work: () => Promise<string | null>) {
    setBusy(true);
    setError("");
    setCopied(false);
    try {
      onChange(await work());
    } catch (err) {
      setError(err instanceof Error ? err.message : "没有成功，请再试一次。");
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      setError("没能自动复制，请长按链接手动复制。");
    }
  }

  function stop() {
    if (!confirm("关掉这个链接？已经发出去的会立刻打不开，重新分享会换一个新链接。")) return;
    void change(async () => {
      await send<void>("DELETE", `/dub/${id}/share`);
      return null;
    });
  }

  return (
    <div className="space-y-2">
      {token ? (
        <div className="space-y-2 rounded-xl border border-[#ecc2b5] bg-[#fbeee9] px-3 py-3">
          <p className="text-xs text-[#97351f]">拿到链接的人不用口令就能看这条视频，看不到别的内容。</p>
          <p className="select-all break-all rounded-lg bg-white px-2.5 py-2 font-mono text-xs text-ink/70">{link}</p>
          <div className="flex flex-wrap items-center gap-2">
            <button onClick={copy} className={BUTTON}>{copied ? "已复制" : "复制链接"}</button>
            {canSend && (
              <button onClick={() => void navigator.share({ title, url: link }).catch(() => undefined)} className={BUTTON}>
                发送给朋友
              </button>
            )}
            <button onClick={stop} disabled={busy} className="ml-auto px-1 py-2 text-xs text-ink/50 underline disabled:opacity-40">
              关闭链接
            </button>
          </div>
        </div>
      ) : (
        <button
          onClick={() => void change(async () => (await send<{ share_token: string }>("POST", `/dub/${id}/share`)).share_token)}
          disabled={busy}
          className={BUTTON}
        >
          {busy ? "生成中" : "分享链接"}
        </button>
      )}
      {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
