import type { DemoProfile, Topic } from "./demo-flow.ts";
import { wellnessTopics } from "./topics.ts";

export const observationKey = "yang-consult-fictional-observation-v1";
export type Outcome = "no-difference" | "less-sleepy";
export type Observations = Partial<Record<DemoProfile, Outcome>>;
export const outcomeLabel = {"no-difference":"试过少量午餐，困倦没有明显变化","less-sleepy":"试过少量午餐，那次没那么困"} as const;

export function readObservations(raw: string | null): Observations {
  if (!raw || raw.length>128) return {};
  try {
    const input:unknown=JSON.parse(raw);
    const result:Observations={};
    if (!input || typeof input!=="object" || Array.isArray(input)) return result;
    for (const id of ["A","B"] as const) {
      if (!Object.prototype.hasOwnProperty.call(input,id)) continue;
      const value=(input as Record<string,unknown>)[id];
      if (value==="no-difference" || value==="less-sleepy") result[id]=value;
    }
    return result;
  } catch { return {}; }
}

export function withObservation(current: Observations, profile: DemoProfile, outcome?: Outcome): Observations {
  const next=readObservations(JSON.stringify(current));
  if (outcome==="no-difference" || outcome==="less-sleepy") next[profile]=outcome;
  else delete next[profile];
  return next;
}

export function observationFollowup(topic: Topic|null, observations: Observations, profile: DemoProfile) {
  if (topic!=="after-meal") return null;
  const outcome=observations[profile];
  if (!outcome) return null;
  return {
    used: outcomeLabel[outcome],
    headline: outcome==="no-difference" ? "先观察规律，不用一再减饭量" : "把这次变化记下来，不必再减饭量",
    step: wellnessTopics["after-meal"].steps[1],
    note: outcome==="no-difference"
      ? "既然这次没看出变化，先不重复同一个尝试。"
      : "一次变化不能说明原因，也不能保证下次一样。",
  } as const;
}
