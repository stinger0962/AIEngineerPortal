import Link from "next/link";
import { notFound } from "next/navigation";
import { sessionAvailable, sessionReleased } from "./route-support";
import SessionClient from "./session-client";
import { normalizeRevision } from "./build-revision";

export const dynamic="force-dynamic";
export const metadata={title:"养 · 对话",robots:{index:false,follow:false}};
export default function YangSession() {
  if(!sessionAvailable()) notFound();
  return <main lang="zh-CN" className="mx-auto max-w-xl space-y-4 px-2 pb-8">
    <Link href="/toolkits/yang" className="inline-flex min-h-11 items-center text-[#355342] underline">← 养</Link>
    <header className="rounded-3xl bg-[#e7efe3] p-5">
      <h1 className="font-display text-3xl text-[#23392d]">跟「养」聊聊</h1>
      <p className="mt-2 text-sm text-[#355342]">输入一句话，说说哪里不舒服，或者你想调整什么。</p>
    </header>
    <SessionClient released={sessionReleased()} pageRevision={normalizeRevision(process.env.PORTAL_BUILD_SHA)}/>
  </main>;
}
