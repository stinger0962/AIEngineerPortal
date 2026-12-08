import Link from "next/link";
import { notFound } from "next/navigation";
import { readingLabAvailable } from "../available";
import { wellnessTopics } from "./topics";

export const metadata = {title: "养 · 日常问答内测", robots: { index: false, follow: false } };

export default function ConsultPreview() {
  if (!readingLabAvailable()) notFound();
  return (
    <main lang="zh-CN" className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养内测工作台</Link>
      <header className="space-y-2 rounded-3xl bg-[#e8f1e5] p-5 sm:p-7">
        <p className="text-sm font-semibold text-[#435c3c]">养 · 内测示例</p>
        <h1 className="font-display text-3xl text-ink">今天哪里不太舒服？</h1>
        <p className="text-sm leading-6 text-ink/75">从常见感受出发，先看一件今天可以试的小事。这个版本只展示人工核对的例子，不收集健康资料，不做诊断。</p>
      </header>
      <div className="space-y-3">
        {Object.entries(wellnessTopics).map(([id, topic]) => (
          <details key={id} className="rounded-2xl border border-[#d5e1d1] bg-white px-4">
            <summary className="min-h-12 cursor-pointer py-3 font-semibold text-[#304a2c]">{topic.title}</summary>
            <div className="space-y-3 border-t border-[#d5e1d1] pb-4 pt-3 text-sm leading-6 text-ink">
              <h2 className="text-base font-semibold">{topic.heading}</h2>
              <ul className="list-disc space-y-2 pl-5">{topic.steps.map(step => <li key={step}>{step}</li>)}</ul>
              <p className="rounded-xl bg-[#f2f6ef] p-3">{topic.boundary}</p>
              <a href={topic.source.href} className="inline-flex min-h-11 items-center text-[#304a2c] underline underline-offset-4">{topic.source.title}</a>
            </div>
          </details>
        ))}
      </div>
    </main>
  );
}
