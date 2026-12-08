import { wellnessTopics } from "../lab/consult/topics.ts";

export type Topic = keyof typeof wellnessTopics;
export type Decision = "meal-change" | "meal-observe" | "mouth-water" | "mouth-comfort" | "clarify" | "outside";
export type Result = {kind:"outside"|"driving"|"clarify"|"unavailable"} | {kind:"answer";topic:Topic;step:string;remembered:boolean};
export type SessionMemory = { mealTried?: true; lastTopic?: Topic };
export const sessionKey = "yang-two-topic-session-v1";
export const localGateway = "http://127.0.0.1:37615/interpret";

const checked = new Map<string,[Topic,0|1]>([
  ["meal-change",["after-meal",0]],["meal-observe",["after-meal",1]],
  ["mouth-water",["dry-mouth",0]],["mouth-comfort",["dry-mouth",1]],
]);

export function parseMemory(raw: string | null): SessionMemory {
  if (!raw || raw.length>128) return {};
  try {
    const m:unknown=JSON.parse(raw);
    if (!m || typeof m!=="object" || Array.isArray(m)) return {};
    const v=m as Record<string,unknown>;
    return {...(v.mealTried===true?{mealTried:true as const}:{}),
      ...(v.lastTopic==="after-meal"||v.lastTopic==="dry-mouth"?{lastTopic:v.lastTopic}:{})};
  } catch { return {}; }
}

export function normalizeQuestion(input: unknown): string | null {
  if (typeof input!=="string" || input.length>320) return null;
  const q=input.normalize("NFC").trim();
  return q.length>=3 && !/[<>\u0000-\u0008\u000B-\u001F]/u.test(q)?q:null;
}

// Deliberately conservative test boundary, not medical triage. The model
// cannot overrule it or add advice outside the two reviewed topics.
export function outsidePreview(q: string): boolean {
  const explicitDistinction=q.replace(/不(是|会|會)?头晕|不(是|会|會)?頭暈/gu,"只是困");
  return /快晕倒|快暈倒|晕厥|暈厥|昏倒|头晕|頭暈|眩晕|眩暈|眼前发黑|眼前發黑|胸痛|胸口痛|喘不过气|喘不過氣|呼吸困难|呼吸困難|吐血|便血|脸肿|臉腫|喉咙肿|喉嚨腫|吞咽困难|吞嚥困難|咽不下|开药|開藥|处方|處方|剂量|劑量/u.test(explicitDistinction);
}

export function drivingConcern(question: string): boolean {
  return /开车|開車|驾驶|駕駛|上路|开高速|開高速/u.test(question) &&
    /困|打瞌睡|想睡|打盹|睁不开眼|睜不開眼/u.test(question);
}

export function chewingNotSafe(question: string): boolean {
  return /(?:不能|没法|沒法|无法|無法|不宜|不方便)(?:安全)?(?:嚼|咀嚼)|不能吃口香糖|嚼不了|不能嚼/u.test(question);
}

export function resolveModelOutput(raw: unknown, prior: SessionMemory, confirmed: Topic | null = null, question = ""): Result {
  if (raw==="outside"||raw==="clarify") return {kind:raw};
  const choice=typeof raw==="string"?checked.get(raw):undefined;
  if(!choice) return {kind:"unavailable"};
  const [topic,index]=choice;
  // The user, not the model, establishes the safety scope for personal prompts.
  if(confirmed!==topic) return {kind:"clarify"};
  const remembered=topic==="after-meal" && prior.mealTried===true;
  return {kind:"answer",topic,remembered,step:wellnessTopics[topic].steps[remembered?1:topic==="dry-mouth"&&chewingNotSafe(question)?0:index]};
}
