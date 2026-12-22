import { API_BASE } from "@/lib/api";

export type Firing = { day: string; outcome: number | null; hit: boolean | null };
export type Signal = {
  id: string; name: string; summary: string; outcome: string; hindsight: boolean; leans: "up" | "down";
  active: boolean | null; score: number | null; mails: boolean;
  firings: Firing[];
  record: { n: number; hits: number; base_pct: number | null };
  state_record?: { active_pct: number; base_pct: number };
};
export type Reading = { id: string; name: string; unit: string; value: number | null; percentile: number | null };
export type History = {
  day: string[]; sh: (number | null)[]; margin: (number | null)[]; etf: (number | null)[]; fragility: (number | null)[];
};
export type Snapshot = {
  as_of: string; updated_at: string; subscribe_enabled: boolean;
  fragility: { score: number | null; threshold: number; parts: { id: string; name: string; percentile: number | null }[] };
  signals: Signal[]; mail_score: number; readings: Reading[]; history: History;
  source_days: Record<string, string | null>; failed_sources: string[];
};

// 子域名由 Caddy 同源转发情绪接口，其余环境沿用门户 API 地址。
function base(): string {
  return window.location.hostname.startsWith("sentiment.") ? "/api/v1" : API_BASE;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${base()}/sentiment${path}`, init);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "请求失败，请稍后再试");
  }
  return res.json();
}

const post = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const getSnapshot = () => request<Snapshot>("/snapshot");
export const subscribe = (email: string) => request("/subscribe", post({ email }));
export const confirmSubscription = (token: string) => request("/confirm", post({ token }));
export const unsubscribe = (token: string) =>
  request(`/unsubscribe?token=${encodeURIComponent(token)}`, { method: "POST" });
