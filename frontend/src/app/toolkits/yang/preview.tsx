"use client";

import Link from "next/link";
import { useState } from "react";
import { examples } from "./answers";
import { resolveQuestion } from "./resolve-question";
import { citationHref } from "./source-link";
import YangLibrary from "./library";

const sampleQuestions = [...examples, "食饮有节、起居有常是什么意思？", "秔米和粳米有什么区别？"];

export default function YangPreview({ allowFreeText = false, sessionEnabled = false }: { allowFreeText?: boolean; sessionEnabled?: boolean }) {
  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const result = submitted ? resolveQuestion(submitted) : null;
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits" className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 蒸馏所</Link>
      <header className="space-y-2">
        <p className="text-sm font-semibold text-[#435c3c]">造 · 公开演示</p>
        <h1 className="font-display text-3xl text-ink sm:text-4xl">养｜中医养生</h1>
        <p className="text-sm leading-6 text-ink/75">点选示例看已审核的问答和古籍出处，也可按书名浏览古籍目录。本演示不收集真实健康资料，不接外部模型，不提供诊断或处方。</p>
      </header>
      {sessionEnabled && <Link href="/toolkits/yang/session" prefetch={false} className="block rounded-2xl bg-[#304a2c] p-4 text-white">
        打开对话
      </Link>}
      <Link href="/toolkits/yang/lab/consult" prefetch={false} className="block space-y-1 rounded-2xl bg-[#e8f1e5] p-4 text-ink focus-visible:outline focus-visible:outline-2">
        <h2 className="text-lg font-semibold">试用日常养生问答</h2>
        <p className="text-sm leading-6">试试饭后犯困、口干舌燥和记住一次尝试的结果。</p>
      </Link>
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center rounded-xl border border-[#a7b9a2] px-4 text-sm text-[#304a2c]">打开养示例工作台</Link>
      <Link href="/toolkits/yang/notes" className="inline-flex min-h-11 items-center rounded-xl border border-[#a7b9a2] px-4 text-sm text-[#304a2c]">打开养生笔记 · 虚构档案</Link>
      <section aria-label="问养生" className="space-y-4 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
        <div className="flex flex-wrap gap-2">
          {sampleQuestions.map((example) => (
            <button key={example} type="button" onClick={() => { setQuestion(example); setSubmitted(example); }}
              className="min-h-11 rounded-xl border border-[#d5e1d1] px-3 py-2 text-left text-sm text-[#304a2c] hover:bg-[#eff5ed] focus-visible:outline focus-visible:outline-2">
              {example}
            </button>
          ))}
        </div>
        {allowFreeText && <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); if (question.trim()) setSubmitted(question.trim()); }}>
          <label htmlFor="yang-question" className="block font-semibold text-ink">你的问题</label>
          <textarea id="yang-question" value={question} maxLength={160} rows={2}
            onChange={(event) => { setQuestion(event.target.value); setSubmitted(null); }}
            className="block w-full rounded-xl border border-[#a7b9a2] bg-white px-3 py-2.5 text-base text-ink" />
          <button type="submit" disabled={!question.trim()} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 text-sm font-semibold text-white disabled:opacity-55 sm:w-auto">查看回答</button>
        </form>}
      </section>
      <YangLibrary allowChapterPicker={allowFreeText} />
      <div aria-live="polite">
        {result && (
          <article className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
            <h2 className="text-lg font-semibold text-ink">{result.title}</h2>
            <p className="text-sm leading-6 text-ink/80">{result.note}</p>
            {result.demoTemplate && <Link className="inline-flex min-h-11 items-center text-sm text-[#304a2c] underline" href="/toolkits/yang/notes?sample=meal">试存一条虚构养生笔记</Link>}
            {result.citations.length > 0 && <ul className="space-y-2 border-t border-[#d5e1d1] pt-3">
              {result.citations.map((source) => (
                <li key={source.url + "#" + source.chapter} className="text-sm leading-6">
                  <span className="mr-2 inline-block rounded bg-[#eff5ed] px-2 text-xs text-[#304a2c]">{source.kind}</span>
                  <a href={citationHref(source)} className="break-words text-[#304a2c] underline underline-offset-4">{source.title} · {source.chapter}</a>
                  {source.excerpt && <blockquote className="text-ink/65">「{source.excerpt}」</blockquote>}
                </li>
              ))}
            </ul>}
          </article>
        )}
      </div>
    </div>
  );
}
