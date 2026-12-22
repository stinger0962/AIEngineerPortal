import type { Metadata } from "next";

const title = "A 股情绪";
const description = "给 A 股情绪信号打分，看它们比基准强多少，信号出现时邮件通知。";

export const metadata: Metadata = {
  metadataBase: new URL("https://sentiment.leipan.cc"),
  title: { absolute: title },
  description,
  openGraph: { title, description, siteName: title, locale: "zh_CN", type: "website" },
  twitter: { card: "summary", title, description },
};

export default function SentimentLayout({ children }: { children: React.ReactNode }) {
  return <div lang="zh-CN">{children}</div>;
}
