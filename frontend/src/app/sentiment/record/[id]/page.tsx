import type { Metadata } from "next";

import { RecordEntry } from "@/components/sentiment/record";
import { seasonAt } from "@/lib/sentiment/season";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const [, y, m, d] = /-(\d{4})-(\d\d)-(\d\d)$/.exec((await params).id) ?? [];
  return { title: { absolute: `${y ? `${y} 年 ${Number(m)} 月 ${Number(d)} 日` : ""}的信号和之后三个月的走势｜A 股情绪` } };
}

export default async function Page({ params }: Props) {
  return <RecordEntry season={seasonAt(Date.now())} id={(await params).id} />;
}
