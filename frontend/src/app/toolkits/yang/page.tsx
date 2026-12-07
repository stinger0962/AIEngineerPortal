import type { Metadata } from "next";
import { notFound } from "next/navigation";
import YangPreview from "./preview";

export const metadata: Metadata = { title: "养 · 中医养生样机", robots: { index: false, follow: false } };

export default function YangPage() {
  if (process.env.NODE_ENV !== "development" || process.env.YANG_PREVIEW !== "1") notFound();
  return <YangPreview />;
}
