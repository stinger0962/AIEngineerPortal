import type { Metadata } from "next";
import { OwnerProvider } from "@/components/toolkits/owner-gate";

const title = "蒸馏所 · 录 Scribe";
const description = "把 YouTube 视频录成带时间点的文字稿，没有字幕也能转写，可以下载字幕文件。";

export const metadata: Metadata = {
  title,
  description,
  openGraph: { title, description, type: "website", siteName: "AI Engineer Portal", locale: "zh_CN" },
  twitter: { card: "summary_large_image", title, description },
};

export default function ScribeLayout({ children }: { children: React.ReactNode }) {
  return <OwnerProvider>{children}</OwnerProvider>;
}
