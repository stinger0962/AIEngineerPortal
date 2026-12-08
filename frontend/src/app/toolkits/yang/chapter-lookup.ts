import { catalogEntries, catalogVersion, type Source } from "./passages.ts";
import { citationHref } from "./source-link.ts";

export type ChapterSource = Source & {
  id: string; edition: string; excerpt: string;
  holding?: Readonly<{ institution: string; shelfmark: string; url: string }>;
};

// Exact, versioned catalogue selections only. This path does not rank text,
// infer intent, invoke a model, or fall back to a different chapter.
export function createChapterLookup<T extends ChapterSource>(entries: readonly T[], catalog: string) {
  const byId = new Map(entries.map((entry) => [entry.id, entry]));
  if (byId.size !== entries.length) throw new Error("Duplicate entry in chapter catalogue.");
  return (id: unknown, version: unknown = catalog) => {
    if (version !== catalog) return { status: "stale_catalog" } as const;
    if (id === "") return { status: "not_selected" } as const;
    const entry = typeof id === "string" && id.length <= 80 ? byId.get(id) : undefined;
    if (!entry) return { status: "not_available" } as const;
    return { status: "found", entry, href: citationHref(entry) } as const;
  };
}

export const lookupChapter = createChapterLookup(catalogEntries, catalogVersion);
