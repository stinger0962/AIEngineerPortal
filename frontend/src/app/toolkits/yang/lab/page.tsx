import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { readingLabAvailable } from "./available";

export const metadata: Metadata = { title: "养 · 内测工作台", robots: { index: false, follow: false } };

const routes = [
  {href:"/toolkits/yang/lab/books", title:"查古籍原文", label:"只查资料",
    description:"按书名和篇章查看原文、底本与出处。不用输入症状，不生成解释或建议。"},
  {href:"/toolkits/yang/notes", title:"查看虚构生活记录", label:"只看演示记录",
    description:"试用饮食、作息等示例记录。档案选择不会带到古籍页，也不会传给模型。"},
];

export default function YangReadingLab() {
  if (!readingLabAvailable()) notFound();
  return (
    <div lang="zh-CN" className="mx-auto max-w-2xl space-y-6">
      <Link href="/toolkits/yang" prefetch={false} className="inline-flex min-h-11 items-center text-sm text-[#435c3c] underline underline-offset-4">← 养｜中医养生</Link>
      <header className="space-y-2">
        <p className="text-sm font-semibold text-[#435c3c]">养 · 开发内测</p>
        <h1 className="font-display text-3xl text-ink sm:text-4xl">查资料和记生活，分开用</h1>
        <p className="text-sm leading-6 text-ink/75">这里只有公开古籍选录和虚构档案。请勿输入或存放真实健康信息。</p>
      </header>
      <Link href="/toolkits/yang/lab/consult" prefetch={false}
        className="block space-y-1 rounded-2xl bg-[#e8f1e5] p-4 text-ink focus-visible:outline focus-visible:outline-2">
        <h2 className="text-lg font-semibold">日常养生问答</h2>
        <p className="text-sm leading-6">先试饭后犯困、口干舌燥两个例子。</p>
      </Link>
      <nav aria-label="养内测功能" className="grid gap-3 sm:grid-cols-2">
        {routes.map(({href,title,label,description})=>(
          <Link key={href} href={href} prefetch={false}
            className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4 hover:bg-[#f2f6ef] focus-visible:outline focus-visible:outline-2 sm:p-5">
            <p className="text-xs font-semibold text-[#435c3c]">{label}</p>
            <h2 className="text-lg font-semibold text-ink">{title}</h2>
            <p className="text-sm leading-6 text-ink/75">{description}</p>
            <span aria-hidden="true" className="text-[#435c3c]">→</span>
          </Link>
        ))}
      </nav>
      <Link href="/toolkits/yang/lab/books?example=shanju" prefetch={false}
        className="inline-flex min-h-11 items-center text-sm font-semibold text-[#435c3c] underline underline-offset-4">
        先看一个对照：《山居四要》的摄生与养生
      </Link>
    </div>
  );
}
