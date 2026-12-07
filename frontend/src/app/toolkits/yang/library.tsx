"use client";

import { useMemo, useState } from "react";
import { createChapterLookup, type ChapterSource } from "./chapter-lookup";
import { citationHref } from "./source-link";
import { catalogEntries, catalogVersion } from "./passages";

type LibraryProps = {
  allowChapterPicker?: boolean;
  openByDefault?: boolean;
  entries?: readonly ChapterSource[];
  version?: string;
};
export default function YangLibrary({ allowChapterPicker = false, openByDefault = false,
  entries = catalogEntries, version = catalogVersion }: LibraryProps) {
  const books = useMemo(() => [...new Set(entries.map(({ title }) => title))], [entries]);
  const lookup = useMemo(() => createChapterLookup(entries, version), [entries, version]);
  const [book, setBook] = useState("");
  const [chapterId, setChapterId] = useState("");
  const selection = lookup(chapterId, version);
  const visible = book ? entries.filter(({ title }) => title === book) : entries;
  const label = (entry: ChapterSource) =>
    visible.some((other) => other.id !== entry.id && other.title === entry.title && other.chapter === entry.chapter)
      ? entry.chapter + " · " + entry.excerpt : entry.chapter;

  return (
    <details open={openByDefault || undefined} className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
      <summary className="cursor-pointer font-semibold text-[#304a2c]">浏览古籍目录 · {books.length} 部 {entries.length} 条</summary>
      <p className="text-sm leading-6 text-ink/75">这是选录的古籍原文和条目标题，不是完整书库或饮食建议。</p>
      <label htmlFor="yang-book" className="block text-sm font-semibold text-ink">按书名筛选</label>
      <select id="yang-book" value={book} onChange={(event) => { setBook(event.target.value); setChapterId(""); }} className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3 text-sm">
        <option value="">全部典籍</option>
        {books.map((item) => <option key={item}>{item}</option>)}
      </select>
      {allowChapterPicker && book && (
        <div className="space-y-2 rounded-xl bg-[#f2f6ef] p-3">
          <label htmlFor="yang-chapter" className="block text-sm font-semibold text-ink">直接选篇章（内测）</label>
          <select id="yang-chapter" value={chapterId} onChange={(event) => setChapterId(event.target.value)} className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3 text-sm">
            <option value="">选择篇章</option>
            {visible.map((entry) => <option key={entry.id} value={entry.id}>{label(entry)}</option>)}
          </select>
          <div role="status" className="space-y-1 text-sm">
            {selection.status === "found" && selection.entry.title === book ? (
              <>
                <blockquote>「{selection.entry.excerpt}」</blockquote>
                <p className="text-xs text-ink/65">{selection.entry.edition}</p>
                <a href={selection.href} className="break-words text-[#304a2c] underline underline-offset-4">查看原文出处</a>
              </>
            ) : chapterId ? <p>选中的篇章不在当前目录，请重新选择。</p> : null}
          </div>
        </div>
      )}
      <ul className="space-y-3">
        {visible.map((entry) => (
          <li key={entry.id} className="space-y-1 border-t border-[#d5e1d1] pt-3 text-sm">
            <a href={citationHref(entry)} className="break-words text-[#304a2c] underline underline-offset-4">{entry.title} · {label(entry)}</a>
            <blockquote className="text-ink/75">「{entry.excerpt}」</blockquote>
            <p className="text-xs text-ink/65">{entry.edition}</p>
          </li>
        ))}
      </ul>
      <p className="text-xs text-ink/65">目录版本：{version}</p>
    </details>
  );
}
