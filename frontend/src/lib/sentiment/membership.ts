import { useSyncExternalStore } from "react";

/** 这个浏览器记得的订阅状态。没有账号，服务器也不对外透露某个邮箱订没订，所以只能记在本机；不存邮箱。 */
export type Membership = "none" | "pending" | "active";

const KEY = "sentiment-membership";
const listeners = new Set<() => void>();
let current: Membership | null = null; // 浏览器禁用存储时，至少这一页内有效

function read(): Membership {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "pending" || saved === "active") return saved;
    return "none";
  } catch {
    return current ?? "none";
  }
}

export function remember(next: Membership): void {
  current = next;
  try {
    if (next === "none") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, next);
  } catch { /* 浏览器禁用了存储 */ }
  listeners.forEach((notify) => notify());
}

/** 在另一个标签页里确认或退订后，这一页也会跟着变。 */
export function useMembership(): Membership {
  return useSyncExternalStore((notify) => {
    listeners.add(notify);
    window.addEventListener("storage", notify);
    return () => { listeners.delete(notify); window.removeEventListener("storage", notify); };
  }, read, () => "none");
}
