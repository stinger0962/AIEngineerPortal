"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { createChapterLookup, type ChapterSource } from "./chapter-lookup";
import { filterCatalogueLabels, filterCatalogueQuote } from "./catalog-filter";
import { citationHref } from "./source-link";
import ReadingEvidenceCard from "./reading-evidence-card";
import ReadingComparisonPanel from "./reading-comparison-panel";
import { comparisonChoices } from "./reading-comparison";
import { catalogEntries, catalogVersion } from "./passages";

type LibraryProps = {
  allowChapterPicker?: boolean;
  openByDefault?: boolean;
  allowLabelFilter?: boolean;
  allowQuoteFilter?: boolean;
  initialComparison?: Readonly<{first:string;second:string}>;
  allowSourceComparison?: boolean;
  allowResultOpening?: boolean;
  entries?: readonly ChapterSource[];
  version?: string;
};
export default function YangLibrary({ allowChapterPicker = false, openByDefault = false,
  entries = catalogEntries, version = catalogVersion, allowLabelFilter = false, allowSourceComparison = false,
  allowResultOpening = false, allowQuoteFilter = false, initialComparison }: LibraryProps) {
  const books = useMemo(() => [...new Set(entries.map(({ title }) => title))], [entries]);
  const lookup = useMemo(() => createChapterLookup(entries, version), [entries, version]);
  const initialEntry = allowSourceComparison && initialComparison
    ? entries.find(entry => entry.id === initialComparison.first) : undefined;
  const [book, setBook] = useState(initialEntry?.title ?? "");
  const [chapterId, setChapterId] = useState(initialEntry?.id ?? "");
  const [presetSecond, setPresetSecond] = useState(initialEntry ? initialComparison?.second : undefined);
  const [keyword, setKeyword] = useState("");
  const [quoteMode, setQuoteMode] = useState(false);
  const [resultOpenCount, setResultOpenCount] = useState(0);
  const [openedFrom, setOpenedFrom] = useState<{ id: string; book: string } | null>(null);
  const [returnFocus, setReturnFocus] = useState("");
  const resultButtons = useRef(new Map<string, HTMLButtonElement>());
  const openedHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (resultOpenCount) openedHeading.current?.focus();
  }, [resultOpenCount]);
  useEffect(() => {
    if (returnFocus) resultButtons.current.get(returnFocus)?.focus();
  }, [returnFocus]);
  const eligible = book ? entries.filter(({ title }) => title === book) : entries;
  const searchQuote = allowQuoteFilter && !!book && quoteMode;
  const visible = searchQuote ? filterCatalogueQuote(entries, book, keyword)
    : allowLabelFilter ? filterCatalogueLabels(eligible, keyword) : eligible;
  const selection = lookup(visible.some(({id}) => id === chapterId) ? chapterId : "", version);
  const resetResultNavigation = () => { setOpenedFrom(null); setReturnFocus(""); setPresetSecond(undefined); };
  const updateKeyword = (value: string) => { resetResultNavigation(); setKeyword(value); setChapterId(""); };
  const changeBook = (value: string) => {
    resetResultNavigation();
    if (searchQuote) setKeyword("");
    setQuoteMode(false);
    setBook(value);
    setChapterId("");
  };
  const openResult = (id: string) => {
    const result = lookup(id, version);
    if (result.status !== "found" || !visible.some((entry) => entry.id === id)) return;
    setReturnFocus("");
    setPresetSecond(undefined);
    setOpenedFrom((previous) => ({ id, book: previous?.book ?? book }));
    setBook(result.entry.title);
    setChapterId(id);
    setResultOpenCount((count) => count + 1);
  };
  const returnToResults = () => {
    if (!openedFrom) return;
    setBook(openedFrom.book);
    setChapterId("");
    setReturnFocus(openedFrom.id);
    setOpenedFrom(null);
  };
  const label = (entry: ChapterSource) =>
    eligible.some((other) => other.id !== entry.id && other.title === entry.title && other.chapter === entry.chapter)
      ? entry.chapter + " · " + entry.excerpt : entry.chapter;

  return (
    <details open={openByDefault || undefined} className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
      <summary className="cursor-pointer font-semibold text-[#304a2c]">浏览古籍目录 · {books.length} 部 {entries.length} 条</summary>
      <p className="text-sm leading-6 text-ink/75">这是选录的古籍原文和条目标题，不是完整书库或饮食建议。</p>
      <label htmlFor="yang-book" className="block text-sm font-semibold text-ink">按书名筛选</label>
      <select id="yang-book" value={book} onChange={(event) => changeBook(event.target.value)} className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3 text-sm">
        <option value="">全部典籍</option>
        {books.map((item) => <option key={item}>{item}</option>)}
      </select>
      {allowLabelFilter && (
        <div className="space-y-2">
          {allowQuoteFilter && book && (
            <button type="button" aria-pressed={searchQuote} onClick={() => {
              updateKeyword(""); setQuoteMode(!searchQuote);
            }} className="min-h-11 rounded-lg border border-[#d5e1d1] px-3 text-sm font-medium text-[#304a2c] aria-pressed:bg-[#e8f1e5]">
              在本书选录中查原句
            </button>
          )}
          <label htmlFor="yang-catalog-label" className="block text-sm font-semibold text-ink">
            {searchQuote ? "查找原句" : "筛选书名或篇章"}
          </label>
          <div className="flex gap-2">
            <input id="yang-catalog-label" type="search" value={keyword} maxLength={40} autoComplete="off"
              spellCheck={false} onChange={(event) => updateKeyword(event.target.value)}
              aria-describedby="yang-catalog-label-help" placeholder={searchQuote ? "输入原文中的连续文字" : "例：保生心鑑、凡例"}
              className="min-h-11 min-w-0 flex-1 rounded-xl border border-[#a7b9a2] px-3 text-base text-ink" />
            {keyword && <button type="button" onClick={() => updateKeyword("")}
              className="min-h-11 shrink-0 rounded-xl border border-[#d5e1d1] px-3 text-sm text-[#304a2c]">清除关键词</button>}
          </div>
          <p id="yang-catalog-label-help" className="text-xs leading-5 text-ink/65">
            {searchQuote ? "只匹配本书已选录的连续原文，保留繁简字形。不搜索症状，输入不会上传或保存。"
              : "仅查书名和篇章标题，不搜索症状。输入不会上传或保存。"}
          </p>
          <p role="status" className="text-sm text-[#304a2c]">
            {visible.length ? `找到 ${visible.length} 条目录条目` : searchQuote
              ? "已选录的原文中没有匹配。不代表整本书没有。"
              : "没有匹配篇章。请换个书名或清除关键词。"}
          </p>
        </div>
      )}
      {allowChapterPicker && book && visible.length > 0 && (
        <div className="space-y-2 rounded-xl bg-[#f2f6ef] p-3">
          <label htmlFor="yang-chapter" className="block text-sm font-semibold text-ink">直接选篇章（内测）</label>
          <select id="yang-chapter" value={chapterId} onChange={(event) => { resetResultNavigation(); setChapterId(event.target.value); }} className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3 text-sm">
            <option value="">选择篇章</option>
            {visible.map((entry) => <option key={entry.id} value={entry.id}>{label(entry)}</option>)}
          </select>
          {selection.status === "found" && selection.entry.title === book ? (
            <div className="space-y-3" key={version + ":" + selection.entry.id}>
              {allowResultOpening && <h2 ref={openedHeading} tabIndex={-1}
                className="scroll-mt-24 rounded-sm text-sm font-semibold text-[#304a2c] focus:outline focus:outline-2 focus:outline-offset-2">
                {selection.entry.title} · {label(selection.entry)}
              </h2>}
              {allowResultOpening && openedFrom && (
                <button type="button" onClick={returnToResults}
                  className="min-h-11 rounded-lg border border-[#d5e1d1] bg-white px-3 text-sm font-medium text-[#304a2c]">
                  返回原搜索结果
                </button>
              )}
              <ReadingEvidenceCard entry={selection.entry} version={version} />
              {allowSourceComparison && <ReadingComparisonPanel
                choices={comparisonChoices(visible, selection.entry)} initialSecond={presetSecond} label={label} version={version} />}
            </div>
          ) : chapterId ? <p role="status">选中的篇章不在当前目录，请重新选择。</p> : null}
        </div>
      )}
      <ul className="space-y-3">
        {visible.map((entry) => (
          <li key={entry.id} className="space-y-1 border-t border-[#d5e1d1] pt-3 text-sm">
            <a href={citationHref(entry)} className="break-words text-[#304a2c] underline underline-offset-4">{entry.title} · {label(entry)}</a>
            <blockquote className="text-ink/75">「{entry.excerpt}」</blockquote>
            <p className="text-xs text-ink/65">{entry.edition}</p>
            {allowResultOpening && allowChapterPicker && (
              <button type="button" onClick={() => openResult(entry.id)}
                ref={(button) => {
                  if (button) resultButtons.current.set(entry.id, button);
                  else resultButtons.current.delete(entry.id);
                }}
                aria-label={`在本页打开：${entry.title} · ${label(entry)}`}
                className="min-h-11 rounded-lg border border-[#d5e1d1] px-3 text-sm font-medium text-[#304a2c]">
                在本页打开
              </button>
            )}
          </li>
        ))}
      </ul>
      <p className="text-xs text-ink/65">目录版本：{version}</p>
    </details>
  );
}
