import type { Metadata } from "next";
import localFont from "next/font/local";

import { palette, seasonAt } from "@/lib/sentiment/season";

// 思源宋体 Heavy 子集（OFL），只含本页标题用字；缺字时退回系统宋体。
const display = localFont({ src: "../../components/sentiment/display.woff2", variable: "--font-sentiment", weight: "900", display: "swap" });

const title = "A 股情绪";
const description = "有些信号出现以后，大盘有大回撤或大反弹的时候会比平时多。这里每天收盘后替你看一遍，哪种出现了，一眼就能看到。";

export const dynamic = "force-dynamic"; // 节气按打开时的日期算

export const metadata: Metadata = {
  metadataBase: new URL("https://sentiment.leipan.cc"),
  title: { absolute: title },
  description,
  openGraph: { title, description, siteName: title, locale: "zh_CN", type: "website" },
  twitter: { card: "summary_large_image", title, description },
};

export default function SentimentLayout({ children }: { children: React.ReactNode }) {
  return <div lang="zh-CN" className={display.variable} style={palette(seasonAt(Date.now()).name) as React.CSSProperties}>{children}</div>;
}
