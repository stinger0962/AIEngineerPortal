import type { Metadata } from "next";
import localFont from "next/font/local";

import { palette, seasonAt } from "@/lib/sentiment/season";

// 思源宋体 Heavy 子集（OFL），只含本页标题用字；缺字时退回系统宋体。
const display = localFont({ src: "../../components/sentiment/display.woff2", variable: "--font-sentiment", weight: "900", display: "swap" });

const title = "A 股情绪";
const description = "每天收盘后更新：市场温度、市场韧性，以及 11 个见顶见底信号和它们的历史命中率。";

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
