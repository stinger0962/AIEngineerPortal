export type Topic = "after-meal" | "dry-mouth";
export type DemoProfile = "A" | "B";
export type Outcome = "no-difference" | "less-sleepy";
export type Detail = "concise" | "standard";
export const memoryKey = "yang-consult-demo-format-v1";

export const exampleInputs = [
  {label: "饭后犯困", text: "我吃完饭就容易犯困"},
  {label: "口干舌燥", text: "我最近容易口干舌燥"},
  {label: "晕碳", text: "吃完饭有点晕碳"},
  {label: "反馈尝试结果", text: "午饭少吃一点，还是一样困"},
  {label: "饭后头晕", text: "我吃完饭后头晕，像要晕倒"},
] as const;

const demoInputs = new Map<string, Topic>([
  ["我吃完饭就容易犯困", "after-meal"], ["吃完饭容易犯困", "after-meal"],
  ["饭后犯困", "after-meal"], ["饭后容易犯困", "after-meal"],
  ["午饭后只想睡，不是头晕", "after-meal"],
  ["我最近容易口干舌燥", "dry-mouth"], ["容易口干舌燥", "dry-mouth"],
  ["口干舌燥", "dry-mouth"], ["我容易口干", "dry-mouth"],
]);

export type DemoDecision = { kind:"reviewed"; topic:Topic } | {kind:"clarify"} | {kind:"outside"} | {kind:"observation"; outcome:Outcome};
const ambiguous = new Set(["晕碳","吃完饭有点晕碳","我吃完饭会晕碳","飯後暈碳"]);

const observationExamples = new Map<string, Outcome>([
  ["午饭少吃一点，还是一样困","no-difference"],
  ["午饭少吃一点，那次没那么困","less-sleepy"],
]);

export function resolveDemoQuestion(text: unknown): DemoDecision {
  if (typeof text !== "string" || text.length > 120) return {kind:"outside"};
  // Exact synthetic examples only; a word inside a longer sentence cannot
  // override symptoms elsewhere, and an unclear label is not a diagnosis.
  const key=text.trim().replace(/[！!。？?]+$/u, "");
  if (ambiguous.has(key)) return {kind:"clarify"};
  const outcome=observationExamples.get(key);
  if (outcome) return {kind:"observation",outcome};
  const topic=demoInputs.get(key);
  return topic ? {kind:"reviewed", topic} : {kind:"outside"};
}

export function demoTopic(text: unknown): Topic | null {
  const decision=resolveDemoQuestion(text);
  return decision.kind==="reviewed"?decision.topic:null;
}

export type Memory = Partial<Record<DemoProfile, Detail>>;
export function readDemoMemory(raw: string | null): Memory {
  if (!raw || raw.length > 128) return {};
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const result: Memory = {};
    for (const id of ["A", "B"] as const) {
      const value = Object.prototype.hasOwnProperty.call(parsed,id) ? (parsed as Record<string, unknown>)[id] : undefined;
      if (value === "concise" || value === "standard") result[id] = value;
    }
    return result;
  } catch { return {}; }
}

export function updateDemoMemory(current: Memory, profile: DemoProfile, detail?: Detail): Memory {
  const result = readDemoMemory(JSON.stringify(current));
  if (detail) result[profile] = detail;
  else delete result[profile];
  return result;
}

export function readingLength(profile: DemoProfile, memory: Memory): 1 | 2 {
  return memory[profile] === "concise" ? 1 : 2;
}
