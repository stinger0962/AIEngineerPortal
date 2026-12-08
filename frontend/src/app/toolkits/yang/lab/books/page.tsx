import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import YangLibrary from "../../library";
import { catalogEntries } from "../../passages";
import { labComparisonPreset, readingLabAdditions, readingLabCatalogVersion } from "../catalog";
import { readingLabAvailable } from "../available";
import BibliographyExamples from "./bibliography-examples";

export const metadata: Metadata = { title: "养 · 古籍原文内测", robots: { index: false, follow: false } };

export default async function YangBooksLab({searchParams}: {
  searchParams: Promise<Record<string,string|string[]|undefined>>;
}) {
  if (!readingLabAvailable()) notFound();
  const preset = labComparisonPreset((await searchParams).example);
  return (
    <div lang="zh-CN" className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养内测工作台</Link>
      <header className="space-y-2">
        <h1 className="font-display text-3xl text-ink sm:text-4xl">查古籍原文</h1>
        <p className="text-sm leading-6 text-ink/75">可直接打开搜索结果，也可按书名和篇章浏览。这里只展示已核对的目录原文，不读取生活记录，也不解读个人症状。</p>
      </header>
      {preset && <aside aria-label="《山居四要》对照解读" className="rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6 text-ink">
        <p className="font-semibold text-[#304a2c]">《山居四要》怎么区分摄生和养生？</p>
        <p>序文把人事、起居和劳逸归为「摄生」，把饮食取舍归为「养生」。这是这篇序的分类，不是现代健康建议。</p>
      </aside>}
      {!preset && <BibliographyExamples />}
      <YangLibrary key={preset?.first ?? "browse"} initialComparison={preset} allowChapterPicker allowQuoteFilter allowLabelFilter allowSourceComparison allowResultOpening openByDefault entries={[...catalogEntries, ...readingLabAdditions]} version={readingLabCatalogVersion} />
      {preset && <BibliographyExamples />}
    </div>
  );
}
