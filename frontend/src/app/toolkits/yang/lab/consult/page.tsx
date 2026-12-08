import Link from "next/link";
import ConsultDemo from "./consult-demo";

export const metadata = {title: "养 · 日常问答示例", robots: { index: false, follow: false } };

export default function ConsultPreview() {
  return (
    <main lang="zh-CN" className="mx-auto max-w-2xl space-y-4 pb-10">
      <Link href="/toolkits/yang/lab" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养示例工作台</Link>
      <header className="relative overflow-hidden rounded-3xl border border-[#c8dac4] bg-[#e7efe3] px-5 py-5 sm:px-7">
        <div aria-hidden="true" className="pointer-events-none absolute -right-5 -top-14 h-44 w-44 rounded-full border-[28px] border-[#d9e7d4]" />
        <div className="relative max-w-md space-y-2">
          <p className="text-xs font-semibold tracking-[0.18em] text-[#435c3c]">养 · 日常问答</p>
          <h1 className="font-display text-3xl leading-tight text-[#243525]">今天哪里不太舒服？</h1>
          <p className="text-sm leading-6 text-[#3c5440]">先找一件今天能试的小事，再看依据。</p>
          <p className="text-xs leading-5 text-[#435c3c]">这里只用虚构示例，不做诊断，也不收集真实健康资料。</p>
        </div>
      </header>
      <ConsultDemo allowDemoTyping={process.env.NODE_ENV === "development"} />
    </main>
  );
}
