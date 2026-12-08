import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import YangLibrary from "../../library";
import { catalogEntries } from "../../passages";
import { readingLabAdditions, readingLabCatalogVersion } from "../catalog";
import { readingLabAvailable } from "../available";
import BibliographyExamples from "./bibliography-examples";

export const metadata: Metadata = { title: "养 · 古籍原文内测", robots: { index: false, follow: false } };

export default function YangBooksLab() {
  if (!readingLabAvailable()) notFound();
  return (
    <div lang="zh-CN" className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养内测工作台</Link>
      <header className="space-y-2">
        <h1 className="font-display text-3xl text-ink sm:text-4xl">查古籍原文</h1>
        <p className="text-sm leading-6 text-ink/75">可直接打开搜索结果，也可按书名和篇章浏览。这里只展示已核对的目录原文，不读取生活记录，也不解读个人症状。</p>
      </header>
      <BibliographyExamples />
      <YangLibrary allowChapterPicker allowQuoteFilter allowLabelFilter allowSourceComparison allowResultOpening openByDefault entries={[...catalogEntries, ...readingLabAdditions]} version={readingLabCatalogVersion} />
    </div>
  );
}
