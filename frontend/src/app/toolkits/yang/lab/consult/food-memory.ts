import type { DemoProfile, Topic } from "./demo-flow";

export type Avoidance = "soy" | "egg";
export type FoodMemory = Partial<Record<DemoProfile, Avoidance>>;
export const foodMemoryKey = "yang-consult-fictional-food-v1";
export const foodLabels = {soy:"豆制品",egg:"鸡蛋"} as const;
const candidates = [{id:"soy", label:"豆腐"}, {id:"egg",label:"鸡蛋"}] as const;
export const foodSource = { label: "MedlinePlus：蛋白质食物示例", href: "https://medlineplus.gov/ency/article/002093.htm" };

export function readFoodMemory(raw: string | null): FoodMemory {
  if (!raw || raw.length > 128) return {};
  try {
    const data: unknown=JSON.parse(raw);
    if (!data || typeof data!=="object" || Array.isArray(data)) return {};
    const out: FoodMemory={};
    for (const id of ["A","B"] as const) {
      if (!Object.prototype.hasOwnProperty.call(data,id)) continue;
      const val=(data as Record<string,unknown>)[id];
      if (val==="soy"||val==="egg") out[id]=val;
    }
    return out;
  } catch { return {}; }
}

export function updateFoodMemory(current: FoodMemory, profile: DemoProfile, value?: Avoidance): FoodMemory {
  const next=readFoodMemory(JSON.stringify(current));
  if (value) next[profile]=value;
  else delete next[profile];
  return next;
}

// One fixed example of a protein food, not an allergy or medication decision.
// An unknown/out-of-scope question never receives a suggested ingredient.
export function selectFoodExample(topic: Topic | null, memory: FoodMemory, profile: DemoProfile) {
  if (topic !== "after-meal") return null;
  const avoidance=memory[profile];
  const selected=candidates.find(c=>c.id!==avoidance);
  return selected ? { selected, used: avoidance } : null;
}
