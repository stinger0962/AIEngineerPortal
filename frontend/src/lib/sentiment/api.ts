import { API_BASE } from "@/lib/api";

export type Firing = { day: string; end?: string; outcome: number | null; hit: boolean | null };
export type Signal = {
  id: string; name: string; plain: string; rule: string; outcome: string; index: "all" | "sh"; hindsight: boolean; leans: "up" | "down";
  active: boolean | null; score: number | null; mails: boolean;
  firings: Firing[];
  record: { n: number; hits: number; base_pct: number | null };
  state_record?: { active_pct: number; base_pct: number };
};
/** 上线后真正提醒过的一次。 */
export type Live = { signal: string; day: string; outcome: number | null; hit: boolean | null };
export type Reading = { id: string; name: string; unit: string; value: number | null; percentile: number | null };
export type History = {
  day: string[]; sh: (number | null)[]; all: (number | null)[]; margin: (number | null)[]; etf: (number | null)[]; fragility: (number | null)[];
};
export type Snapshot = {
  as_of: string; updated_at: string; subscribe_enabled: boolean;
  fragility: { score: number | null; threshold: number; parts: { id: string; name: string; percentile: number | null }[] };
  live?: Live[]; live_since?: string;
  signals: Signal[]; mail_score: number; readings: Reading[]; history: History;
  source_days: Record<string, string | null>; failed_sources: string[];
};

// 子域名由 Caddy 同源转发情绪接口，其余环境沿用门户 API 地址。
function base(): string {
  return window.location.hostname.startsWith("sentiment.") ? "/api/v1" : API_BASE;
}

/** 首次回填还没完成。 */
export class NotReady extends Error {
  constructor(readonly done: number, readonly total: number, readonly failed: Record<string, string>) { super("数据尚未就绪"); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${base()}/sentiment${path}`, init);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    if (body?.detail?.code === "loading") throw new NotReady(body.detail.done, body.detail.total, body.detail.failed);
    throw new Error(typeof body?.detail === "string" ? body.detail : "请求失败，请稍后再试");
  }
  return res.json();
}

const post = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

/** 刚升级时，服务器上可能还是旧格式的快照，等下一次更新才会换掉。 */
function upgrade(data: Snapshot): Snapshot {
  if (data.history.all) return data;
  return { ...data, history: { ...data.history, all: data.history.sh }, signals: data.signals.map((s) => ({ ...s, index: "sh", plain: s.plain ?? "", rule: s.rule ?? "", outcome: s.leans === "up" ? "涨了" : "跌了" })) };
}

export const getSnapshot = () => request<Snapshot>("/snapshot").then(upgrade);
export const subscribe = (email: string, weekly: boolean) => request("/subscribe", post({ email, weekly, source: source() }));
export const confirmSubscription = (token: string, weekly = false) => request<{ status: string }>("/confirm", post({ token, weekly }));
export const unsubscribe = (token: string, weeklyOnly = false) =>
  request<{ status: string }>(`/unsubscribe?token=${encodeURIComponent(token)}${weeklyOnly ? "&weekly_only=true" : ""}`, { method: "POST" });

const SOURCE = "sentiment-source";

/** 这次访问从哪来：链接上的 ?from=，其次是来路网站。只存在这个标签页里。 */
function source(): string {
  try {
    const known = sessionStorage.getItem(SOURCE);
    if (known) return known;
  } catch { /* 浏览器禁用了存储 */ }
  const from = new URLSearchParams(window.location.search).get("from");
  let host = "";
  try { host = new URL(document.referrer).hostname; } catch { /* 没有来路 */ }
  if (host === window.location.hostname) host = "";
  return from || host || (/MicroMessenger/.test(navigator.userAgent) ? "wechat" : "direct");
}

/** 每个标签页只计一次访问。 */
export function countVisit(): void {
  try {
    if (sessionStorage.getItem(SOURCE)) return;
    const from = source();
    sessionStorage.setItem(SOURCE, from);
    void fetch(`${base()}/sentiment/visit`, { ...post({ source: from }), keepalive: true }).catch(() => {});
  } catch { /* 计数失败不影响使用 */ }
}
