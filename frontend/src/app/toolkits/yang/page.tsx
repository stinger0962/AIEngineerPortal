import type { Metadata } from "next";
import YangPreview from "./preview";
import { readingLabAvailable } from "./lab/available";

export const metadata: Metadata = { title: "养 · 中医养生样机", robots: { index: false, follow: false } };

export default function YangPage() {
  return <YangPreview showReadingLab={readingLabAvailable()} allowFreeText={process.env.NODE_ENV === "development" && process.env.YANG_PREVIEW === "1"} />;
}
