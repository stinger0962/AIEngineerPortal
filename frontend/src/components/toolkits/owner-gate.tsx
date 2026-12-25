"use client";

import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { API_BASE } from "@/lib/api";
import { SIGNED_OUT } from "@/lib/toolkit-jobs";

type State = "checking" | "open" | "locked";

const Owner = createContext<{ state: State; open: () => void }>({ state: "checking", open: () => {} });

/** True once this browser may start and delete things. When no passcode is set on the
 *  server, that is always. */
export function useIsOwner(): boolean {
  return useContext(Owner).state === "open";
}

/** Knows whether this browser gave the passcode. Finished items show either way. */
export function OwnerProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>("checking");

  useEffect(() => {
    fetch(`${API_BASE}/owner`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { signed_in: true }))
      .then((s: { signed_in: boolean }) => setState(s.signed_in ? "open" : "locked"))
      .catch(() => setState("open")); // offline: let the page show its own message
  }, []);

  useEffect(() => {
    const lock = () => setState("locked");
    window.addEventListener(SIGNED_OUT, lock);
    return () => window.removeEventListener(SIGNED_OUT, lock);
  }, []);

  return <Owner.Provider value={{ state, open: () => setState("open") }}>{children}</Owner.Provider>;
}

/** Shows its children to the owner, and asks everyone else for the passcode. */
export function OwnerOnly({ children }: { children: ReactNode }) {
  const { state, open } = useContext(Owner);
  const [passcode, setPasscode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
        setPasscode("");
        open();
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

  if (state === "checking") return null;
  if (state === "open") return <>{children}</>;
  return (
    <form onSubmit={signIn} className="space-y-4">
      <div>
        <h2 className="font-display text-xl text-ink">访问口令</h2>
        <p className="mt-1 text-sm text-ink/60">每次生成都要花钱，要有口令才能用。看成品不用口令。输入一次，这台设备半年内不用再输。</p>
      </div>
      <input
        type="password"
        value={passcode}
        onChange={(e) => setPasscode(e.target.value)}
        aria-label="访问口令"
        autoComplete="current-password"
        className="w-full rounded-xl border border-ink/15 bg-white px-3 py-2.5 text-base text-ink outline-none focus:border-[#b9472f]"
      />
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <button
        disabled={busy || !passcode.trim()}
        className="w-full rounded-xl bg-[#b9472f] py-3 text-sm font-semibold text-white disabled:opacity-40"
      >
        进入
      </button>
    </form>
  );
}
