import { catalogEntries, catalogVersion } from "./passages.ts";
import { citationHref } from "./source-link.ts";

// Exact, versioned catalogue selections only. This path does not rank text,
// infer intent, invoke a model, or fall back to a different chapter.
const byId = new Map(catalogEntries.map((entry) => [entry.id, entry]));
export function lookupChapter(id: unknown, version: unknown = catalogVersion) {
  if (version !== catalogVersion) return { status: "stale_catalog" } as const;
  if (id === "") return { status: "not_selected" } as const;
  const entry = typeof id === "string" && id.length <= 80 ? byId.get(id) : undefined;
  if (!entry) return { status: "not_available" } as const;
  return { status: "found", entry, href: citationHref(entry) } as const;
}
