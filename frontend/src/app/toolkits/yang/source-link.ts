import type { Source } from "./passages.ts";

export function citationHref(source: Source): string {
  // The locator is reviewed alongside the passage, not built from user/model text.
  // A supporting browser will try to highlight it; the book URL is the fallback.
  if (source.kind !== "古籍" || !source.locate) return source.url;
  const url = new URL(source.url);
  if (url.origin !== "https://jicheng.tw" || !url.pathname.startsWith("/tcm/book/") || url.hash) return source.url;
  const locator = encodeURIComponent(source.locate).replace(/-/g, "%2D");
  url.hash = ":~:text=" + locator;
  return url.href;
}
