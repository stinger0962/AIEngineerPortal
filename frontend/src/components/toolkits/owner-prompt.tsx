"use client";

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { API_BASE } from "@/lib/api";
import { setPrompt } from "@/lib/owner";

/** The page, plus the box that asks for the passcode when something needs it. */
export function OwnerPrompt({ children }: { children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const answer = useRef<(ok: boolean) => void>(() => undefined);
  const [passcode, setPasscode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setPrompt(
      () =>
        new Promise((resolve) => {
          answer.current(false); // an earlier question nobody answered
          answer.current = resolve;
          setPasscode("");
          setError("");
          if (!dialog.current?.open) dialog.current?.showModal();
        }),
    );
    return () => setPrompt(null);
  }, []);

  function close(ok: boolean) {
    answer.current(ok);
    dialog.current?.close();
  }

  async function signIn(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/owner/sign-in`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode }),
      });
      if (response.ok) {
        close(true);
        return;
      }
      const body = await response.json().catch(() => null);
      setError(typeof body?.detail === "string" ? body.detail : "没有成功，请再试一次。");
    } catch {
      setError("网络断了，请检查后再试。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {children}
      <dialog
        ref={dialog}
        onClose={() => answer.current(false)}
        aria-labelledby="owner-prompt-title"
        className="w-[min(92vw,24rem)] rounded-[28px] border border-ink/10 bg-white p-6 text-ink shadow-panel backdrop:bg-ink/40"
      >
        <form onSubmit={signIn} className="space-y-4">
          <div>
            <h2 id="owner-prompt-title" className="font-display text-xl">访问口令</h2>
            <p className="mt-1 text-sm text-ink/60">看不用口令，生成和删除要。输入一次，这台设备半年内不用再输。</p>
          </div>
          <input
            type="password"
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            aria-label="访问口令"
            autoComplete="current-password"
            className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-base outline-none focus:border-[#b9472f]"
          />
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <div className="flex gap-2">
            <button type="button" onClick={() => close(false)} className="flex-1 rounded-xl border border-ink/15 py-3 text-sm font-semibold text-ink/60">
              取消
            </button>
            <button
              disabled={busy || !passcode.trim()}
              className="flex-1 rounded-xl bg-[#b9472f] py-3 text-sm font-semibold text-white disabled:opacity-40"
            >
              确定
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

/** Under a voice list that leaves out the owner's own voices. */
export function OwnVoiceHint({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="text-[11px] text-ink/50 underline hover:text-ink">
      输入口令，用自己的声音
    </button>
  );
}
