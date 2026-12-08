import Link from "next/link";
import { notFound } from "next/navigation";
import { readingLabAvailable } from "../available";
import ConsultDemo from "./consult-demo";

export const metadata = {title: "养 · 日常问答内测", robots: { index: false, follow: false } };

export default function ConsultPreview() {
  if (!readingLabAvailable()) notFound();
  return (
    <main lang="zh-CN" className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养内测工作台</Link>
      <header className="space-y-2 rounded-3xl bg-[#e8f1e5] p-5 sm:p-7">
        <p className="text-sm font-semibold text-[#435c3c]">养 · 内测示例</p>
        <h1 className="font-display text-3xl text-ink">今天哪里不太舒服？</h1>
        <p className="text-sm leading-6 text-ink/75">从常见感受出发，先看一件今天可以试的小事。请只用虚构示例。这里是人工审核的有限演示，不做诊断，请不要输入真实健康资料。</p>
      </header>
      <ConsultDemo />
    </main>
  );
}
