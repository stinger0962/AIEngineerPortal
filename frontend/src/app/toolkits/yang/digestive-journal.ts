import type { ProfileId } from "./demo-notes.ts";

const days = ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"] as const;
type Day = typeof days[number];
type Entry = Readonly<{
  date: Day;
  afterMeal: "comfortable" | "full" | "bloating";
  mealTiming: "regular" | "late";
  sleep: "usual" | "short";
}>;

const sample: Record<ProfileId, readonly Entry[]> = {
  alpha: [
    { date: "2026-11-28", afterMeal: "comfortable", mealTiming: "regular", sleep: "usual" },
    { date: "2026-11-30", afterMeal: "full", mealTiming: "late", sleep: "short" },
    { date: "2026-12-02", afterMeal: "bloating", mealTiming: "regular", sleep: "usual" },
    { date: "2026-12-04", afterMeal: "comfortable", mealTiming: "late", sleep: "usual" },
  ],
  beta: [
    { date: "2026-11-29", afterMeal: "comfortable", mealTiming: "regular", sleep: "usual" },
    { date: "2026-12-01", afterMeal: "comfortable", mealTiming: "regular", sleep: "short" },
  ],
};

export const journalLabels = {
  afterMeal: { comfortable: "未记录不适", full: "餐后饱胀", bloating: "腹胀" },
  mealTiming: { regular: "按平时用餐", late: "较平时晚用餐" },
  sleep: { usual: "睡眠和平时相近", short: "睡眠较平时短" },
} as const;

export function digestiveJournal(profile: ProfileId | null) {
  if (profile !== "alpha" && profile !== "beta") return null;
  const entries = sample[profile];
  const byDate = new Map(entries.map((entry) => [entry.date, entry]));
  return {
    loggedDays: entries.length,
    discomfortDays: entries.filter(({ afterMeal }) => afterMeal !== "comfortable").length,
    days: [...days].reverse().map(date => ({ date, entry: byDate.get(date) ?? null })),
  };
}
