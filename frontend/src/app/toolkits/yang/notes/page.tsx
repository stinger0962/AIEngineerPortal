import type { Metadata } from "next";
import DemoNotes from "./preview";
import { readDemoTemplate } from "../demo-notes";

export const metadata: Metadata = { title: "养 · 虚构档案", robots: { index: false, follow: false } };

export default async function NotesPage({ searchParams }: { searchParams: Promise<{ sample?: string | string[] }> }) {
  return <DemoNotes template={readDemoTemplate((await searchParams).sample)} showDigestiveJournal={process.env.NODE_ENV === "development" && process.env.YANG_DIGESTIVE_PREVIEW === "1"} />;
}
