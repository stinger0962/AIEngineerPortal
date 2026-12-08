import type { DemoDecision, Topic } from "./demo-flow.ts";
import { wellnessTopics } from "./topics.ts";

const goals = ["meal-adjustment","pattern-note","drink-at-meal","dry-mouth-comfort"] as const;
export type WellnessGoal = (typeof goals)[number];
const goalText: Record<WellnessGoal,string> = {
  "meal-adjustment":"想先了解下一顿饭怎么搭配",
  "pattern-note":"这次只想先观察和记录饭后困倦的规律",
  "drink-at-meal":"想先看用餐时的喝水办法",
  "dry-mouth-comfort":"想了解喝水之外、适合时可尝试的口腔舒适办法",
};
const goalTopic: Record<WellnessGoal,Topic> = {
  "meal-adjustment":"after-meal", "pattern-note":"after-meal",
  "drink-at-meal":"dry-mouth", "dry-mouth-comfort":"dry-mouth",
};
type PlanKey = "first"|"second";
type PlanInput = Readonly<{topic:Topic; objective:string; choices:readonly Readonly<{id:PlanKey;text:string}>[]}>;

// Accept only explicit in-scope decisions and a fixed reviewed objective token.
// Do not forward the question itself, preference fields, or the profile object.
export function reviewedPlanInput(decision: DemoDecision, goal: unknown, reverse = false): PlanInput | null {
  if (decision.kind!=="reviewed" || typeof goal!=="string" || !goals.some(key=>key===goal)) return null;
  const allowed=goal as WellnessGoal;
  if (goalTopic[allowed]!==decision.topic) return null;
  const topic=wellnessTopics[decision.topic];
  const choices: PlanInput["choices"]=[
    {id:"first",text:topic.steps[0]},
    {id:"second",text:topic.steps[1]},
  ];
  return {topic:decision.topic, objective:goalText[allowed],choices:reverse?[...choices].reverse():choices};
}

// Select exact IDs. Model-written words, links and sources are never rendered.
// Scope, source attribution and the safety boundary remain deterministic.
export function useReviewedPlan(input: PlanInput | null, selection: unknown) {
  if (!input) return null;
  const card=wellnessTopics[input.topic];
  const chosen = selection==="first" || selection==="second" ? selection : null;
  const choice = chosen ?? "first";
  return {
    status:chosen?"selected":"fallback",
    id:choice,
    text:card.steps[choice==="first"?0:1],
    source:card.source,
    boundary:card.boundary,
  } as const;
}
