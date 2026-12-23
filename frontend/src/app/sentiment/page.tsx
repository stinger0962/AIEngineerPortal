import { SentimentDashboard } from "@/components/sentiment/dashboard";
import { seasonAt } from "@/lib/sentiment/season";

export default function SentimentPage() {
  return <SentimentDashboard season={seasonAt(Date.now())} />;
}
