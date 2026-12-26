"use client";

import { useCallback, useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";

// Everyone may look at the 造 pages. Making, changing or deleting something takes the
// owner's passcode, which OwnerPrompt asks for at that moment and only once per device.

/** Fired after this browser signed in. */
const SIGNED_IN = "toolkit-signed-in";

let prompt: (() => Promise<boolean>) | null = null;
let signedIn = false;

/** OwnerPrompt registers how to ask; the function resolves to false when the user gives up. */
export function setPrompt(ask: (() => Promise<boolean>) | null) {
  prompt = ask;
}

async function status(): Promise<{ protected: boolean; signed_in: boolean } | null> {
  try {
    const response = await fetch(`${API_BASE}/owner`, { cache: "no-store" });
    return response.ok ? await response.json() : null;
  } catch {
    return null; // offline: the request itself will say so
  }
}

/** Resolves once this browser may change things; rejects when the user doesn't sign in. */
export async function ensureOwner(): Promise<void> {
  if (signedIn) return;
  const now = await status();
  if (!now) return;
  if (!now.signed_in) {
    if (!prompt) return;
    if (!(await prompt())) throw new Error("没有输入口令，所以没有操作。");
  }
  signedIn = true; // here, or a moment ago in another tab
  window.dispatchEvent(new Event(SIGNED_IN));
}

/** The server said no: ask again next time. */
export function forgetSignIn() {
  signedIn = false;
}

/** Runs `refresh` when this browser signs in: the owner sees more than a visitor. */
export function useSignedIn(refresh: () => void) {
  useEffect(() => {
    window.addEventListener(SIGNED_IN, refresh);
    return () => window.removeEventListener(SIGNED_IN, refresh);
  }, [refresh]);
}

export interface Voice {
  voice_id: string;
  name: string;
  gender: "female" | "male" | "mine";
}

/** The narration voices. The owner's own ones are listed only after signing in. */
export function useVoices() {
  const [voices, setVoices] = useState<Voice[]>([]);
  const [locked, setLocked] = useState(false);
  const load = useCallback(() => {
    fetch(`${API_BASE}/podcast/voices`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : []))
      .then((data: Voice[]) => setVoices(data))
      .catch(() => setVoices([]));
    void status().then((now) => setLocked(now !== null && now.protected && !now.signed_in));
  }, []);
  useEffect(load, [load]);
  useSignedIn(load);
  return { voices, locked };
}
