import type { Metadata } from "next";

const title = "A 股情绪";
const description = "跟踪融资盘、宽基 ETF 份额与市场脆弱度，信号出现时邮件通知。";

export const metadata: Metadata = {
  metadataBase: new URL("https://sentiment.leipan.cc"),
  title: { absolute: title },
  description,
  openGraph: { title, description, siteName: title, locale: "zh_CN", type: "website" },
};

export default function SentimentLayout({ children }: { children: React.ReactNode }) {
  return <div lang="zh-CN">{children}</div>;
}
