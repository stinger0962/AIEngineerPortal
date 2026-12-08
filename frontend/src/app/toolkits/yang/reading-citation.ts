import type { ChapterSource } from "./chapter-lookup.ts";
import { citationHref } from "./source-link.ts";

// A copyable note is deliberately limited to the exact catalogue record.
// No inference, alternate edition, calendar conversion, or free text.
export function readingCitation(entry: ChapterSource, version: string): string {
  return [
    `原文：「${entry.excerpt}」`,
    `书名：《${entry.title}》`,
    `篇章：${entry.chapter}`,
    `底本：${entry.edition}`,
    `原文出处：${citationHref(entry)}`,
    `目录版本：${version}`,
  ].join("\n");
}
