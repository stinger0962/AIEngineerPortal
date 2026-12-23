import type { Metadata } from "next";

import { RecordList } from "@/components/sentiment/record";
import { seasonAt } from "@/lib/sentiment/season";

export const metadata: Metadata = { title: { absolute: "成绩单：每一次苗头，后来怎样｜A 股情绪" } };

export default function Page() {
  return <RecordList season={seasonAt(Date.now())} />;
}
