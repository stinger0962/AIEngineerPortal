"use client";

import Link from "next/link";
import { useState } from "react";
import { answerQuestion, examples } from "./answers";
import { lookupCitations } from "./citation-adapter";
import { explainClassicalPhrase } from "./classical-explanations";
import { citationHref } from "./source-link";
import YangLibrary from "./library";

export default function YangPreview() {
  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const answer = submitted ? answerQuestion(submitted) : null;
  const explanation = submitted && !answer ? explainClassicalPhrase(submitted) : null;
  const libraryHits = submitted && !answer && !explanation ? lookupCitations(submitted).citations : [];
  const citations = answer?.citations ?? explanation?.citations ?? libraryHits;
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits" className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 蒸馏所</Link>
      <header className="space-y-2">
        <p className="text-sm font-semibold text-[#435c3c]">造 · 开发样机</p>
        <h1 className="font-display text-3xl text-ink sm:text-4xl">养｜中医养生</h1>
        <p className="text-sm leading-6 text-ink/75">先从三道示例看出处。可以输入书名或主题查原文，也可以问「食饮有节是什么意思」。只提供已审核的问答和古籍释义，不保存问题、不接外部模型。不是诊断或处方工具，请勿输入可识别的个人资料。</p>
      </header>
      <Link href="/toolkits/yang/notes" className="inline-flex min-h-11 items-center rounded-xl border border-[#a7b9a2] px-4 text-sm text-[#304a2c]">打开养生笔记 · 虚构档案</Link>
      <section aria-label="问养生" className="space-y-4 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
        <div className="flex flex-wrap gap-2">
          {examples.map((example) => (
            <button key={example} type="button" onClick={() => { setQuestion(example); setSubmitted(example); }}
              className="min-h-11 rounded-xl border border-[#d5e1d1] px-3 py-2 text-left text-sm text-[#304a2c] hover:bg-[#eff5ed] focus-visible:outline focus-visible:outline-2">
              {example}
            </button>
          ))}
        </div>
        <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); if (question.trim()) setSubmitted(question.trim()); }}>
          <label htmlFor="yang-question" className="block font-semibold text-ink">你的问题</label>
          <textarea id="yang-question" value={question} maxLength={160} rows={2}
            onChange={(event) => { setQuestion(event.target.value); setSubmitted(null); }}
            className="block w-full rounded-xl border border-[#a7b9a2] bg-white px-3 py-2.5 text-base text-ink" />
          <button type="submit" disabled={!question.trim()} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 text-sm font-semibold text-white disabled:opacity-55 sm:w-auto">查看回答</button>
        </form>
      </section>
      <YangLibrary />
      <div aria-live="polite">
        {submitted && (
          <article className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
            <h2 className="text-lg font-semibold text-ink">{answer?.title ?? explanation?.title ?? (libraryHits.length ? "找到相关古籍原文" : "没有找到匹配的资料或审核回答")}</h2>
            <p className="text-sm leading-6 text-ink/80">{answer?.note ?? explanation?.note ?? (libraryHits.length ? "以下是历史资料，不是针对个人症状的养生或治疗建议。" : "可以试用示例，或输入书名查原文。样机不会猜测原因或给调理方案；遇到持续、加重或紧急的症状，请及时寻求专业医疗帮助。")}</p>
            {answer?.demoTemplate && <Link className="inline-flex min-h-11 items-center text-sm text-[#304a2c] underline" href="/toolkits/yang/notes?sample=meal">试存一条虚构养生笔记</Link>}
            {citations.length > 0 && <ul className="space-y-2 border-t border-[#d5e1d1] pt-3">
              {citations.map((source) => (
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
