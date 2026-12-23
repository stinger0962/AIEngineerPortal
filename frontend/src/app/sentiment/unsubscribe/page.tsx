import { TokenAction } from "@/components/sentiment/token-action";

export const metadata = { robots: { index: false }, referrer: "no-referrer" as const };

export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string; weekly?: string }> }) {
  const { token, weekly } = await searchParams;
  return <TokenAction kind="unsubscribe" token={typeof token === "string" ? token : ""} fromWeekly={weekly === "1"} />;
}
