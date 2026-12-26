import { API_BASE } from "@/lib/api";

/** 满三个月以后才有结果；swing 是从顶部回撤（或从底部反弹）的幅度，early 是在那之前先走反的幅度，都是正数。 */
export type Result = { swing: number | null; early: number | null; net: number | null; turn_day: number | null; hit: boolean | null };
export type Firing = Result & { day: string; end?: string };
export type Tally = { n: number; hits: number; base_pct: number | null };
export type Signal = {
  id: string; name: string; plain: string; rule: string; leans: "up" | "down"; kind: "main" | "combo" | "lane" | "trial"; mails: boolean;
  active: boolean | null; firings: Firing[]; lit: [string, string][];
  record: Tally; earlier: Tally & { from?: number };
  /** 网站的数据不够早时，更早的成绩另外给出，没有逐次的记录。 */
  older?: Tally & { from: number };
  /** 只看一天的信号：2019 年以来又达到条件、但离上一次不满三个月而没有计入的天数，其中落空的天数，以及最近一次达到条件是哪天。 */
  again?: { days: number; misses: number; last: string | null };
  /** 试用的信号：从哪天起单独记账，之后出现几次、几次有了结果、命中几次。 */
  trial?: { since: string; seen: number; n: number; hits: number };
  /** 命中的那些次里，掉头之前先走反 3% 以上的有几次；过半就算偏早（leads）。网站刚升级时可能还是旧数据，没有 ahead。 */
  temper: { since: number; hits: number; ahead?: number; leads?: boolean; turn_day: number; worst: number } | null;
};
type Share = { days: number; pct: number | null };
/** 上线后真正提醒过的一次。 */
export type Live = Firing & { signal: string };
/** 温度的一个组成部分；percentile 越高越热。 */
export type Reading = { id: string; value: number | null; percentile: number | null };
export type History = {
  day: string[]; sh: (number | null)[]; all: (number | null)[]; margin: (number | null)[]; etf: (number | null)[]; temperature: (number | null)[];
};
export type Snapshot = {
  as_of: string; updated_at: string; subscribe_enabled: boolean;
  fragility: { strength: number | null; record: { fall: number | null; fall_base: number | null; rise: number | null; rise_base: number | null }; parts: { id: string; name: string; percentile: number | null }[] };
  temperature: { score: number | null; bands: { name: string; from: number; year_pct: number | null; up_pct: number | null }[]; strengths: { name: string; from: number }[] };
  /** 大盘一个月涨（跌）满 5% 的日子里，融资余额也增（减）、ETF 份额增加的比例。 */
  money: { margin_rise: number; margin_fall: number; etf_fall: number; etf_any: number };
  live?: Live[]; live_since?: string;
  signals: Signal[]; together: { count: number; more: boolean; record: Share; earlier: Share }[]; readings: Reading[]; history: History;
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

/** 刚升级时，服务器上还是旧格式的快照，等更新任务跑完（几分钟）才会换掉。 */
function current(data: Snapshot): Snapshot {
  if (!data.temperature) throw new NotReady(0, 0, {});
  return data;
}

export const getSnapshot = () => request<Snapshot>("/snapshot").then(current);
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
