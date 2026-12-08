import type { ChapterSource } from "./chapter-lookup.ts";

// Comparison never supplies an inferred pair or a different book. Each
// user-chosen catalogue record remains independent evidence.
export function comparisonChoices<T extends ChapterSource>(visible: readonly T[], primary: T): T[] {
  if (!visible.some(({id}) => id === primary.id)) return [];
  return visible.filter(({id,title}) => title === primary.title && id !== primary.id);
}
