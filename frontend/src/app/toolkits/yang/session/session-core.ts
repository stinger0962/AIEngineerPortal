import { wellnessTopics } from "../lab/consult/topics.ts";

// The third topic is local-session only. The published preset catalog is unchanged.
export const sessionTopics={
  ...wellnessTopics,
  "meal-fullness":{
    title:"饭后容易胀满",
    steps:[
      "先留意饭后胀满和吃了什么、喝了什么是否反复一起出现。油腻食物或碳酸饮料对一些人会有影响，但不必一上来就把所有这类食物都停掉。",
      "单凭饭后胀满，不能断定是「胃弱」或功能性消化不良。先把不适发生的时间、持续多久和当时的饮食记下来；如果一直不好或反复出现，可以带着记录找医生评估。",
    ],
    boundary:"如果有黑色柏油样便、吐血、持续剧烈腹痛、吞咽困难，或没有刻意减重却变瘦，尽快就医，不要只靠改饮食。",
    source:{title:"美国国立糖尿病、消化和肾脏疾病研究所：消化不良与饮食",
      href:"https://www.niddk.nih.gov/health-information/digestive-diseases/indigestion-dyspepsia/eating-diet-nutrition"},
    safetySource:{title:"哪些情况应及时就医",
      href:"https://www.niddk.nih.gov/health-information/digestive-diseases/indigestion-dyspepsia/symptoms-causes"},
  },
} as const;

export type Topic = keyof typeof sessionTopics;
export function isTopic(value:unknown):value is Topic {
  return value==="after-meal"||value==="dry-mouth"||value==="meal-fullness";
}
export type Decision = "meal-change" | "meal-observe" | "mouth-water" | "mouth-comfort" | "fullness-food" | "fullness-observe" | "clarify" | "outside";
export type Result = {kind:"outside"|"driving"|"clarify"|"unavailable"} | {kind:"answer";topic:Topic;step:string;remembered:boolean};
export type SessionMemory = { mealTried?: true; lastTopic?: Topic };
export const localGateway = "http://127.0.0.1:37615/interpret";

const checked = new Map<string,[Topic,0|1]>([
  ["meal-change",["after-meal",0]],["meal-observe",["after-meal",1]],
  ["mouth-water",["dry-mouth",0]],["mouth-comfort",["dry-mouth",1]],
  ["fullness-food",["meal-fullness",0]],["fullness-observe",["meal-fullness",1]],
]);

export function parseMemory(raw: string | null): SessionMemory {
  if (!raw || raw.length>128) return {};
  try {
    const m:unknown=JSON.parse(raw);
    if (!m || typeof m!=="object" || Array.isArray(m)) return {};
    const v=m as Record<string,unknown>;
    return {...(v.mealTried===true?{mealTried:true as const}:{}),
      ...(isTopic(v.lastTopic)?{lastTopic:v.lastTopic}:{})};
  } catch { return {}; }
}

export function normalizeQuestion(input: unknown): string | null {
  if (typeof input!=="string" || input.length>320) return null;
  const q=input.normalize("NFC").trim();
  return q.length>=3 && !/[<>\u0000-\u0008\u000B-\u001F]/u.test(q)?q:null;
}

// A narrow opt-in suggestion, not general extraction. Nothing is written
// by typing a message. Only a reviewed after-meal reply can offer this flag.
export function offersMealMemory(question:string,result:Result,prior:SessionMemory):boolean {
  if (result.kind!=="answer" || result.topic!=="after-meal" || prior.mealTried || outsidePreview(question) || drivingConcern(question)) return false;
  return /^(?:我)?(?:午餐|午饭)(?:吃少了|少吃了(?:一点)?|减量了?)[，, ]*(?:但是|但)?(?:还是困|依然困|还是想睡)(?:[。！!]|[，, ]*(?:接下来|下一步|然后)?(?:怎么办|可以怎么调整)[？?。]?)?$/u.test(question);
}

// Deliberately conservative test boundary, not medical triage. The model
// cannot overrule it or add advice outside the two reviewed topics.
export function outsidePreview(q: string): boolean {
  const explicitDistinction=q.replace(/不(是|会|會)?头晕|不(是|会|會)?頭暈/gu,"只是困");
  return /快晕倒|快暈倒|晕厥|暈厥|昏倒|头晕|頭暈|眩晕|眩暈|眼前发黑|眼前發黑|胸痛|胸口痛|喘不过气|喘不過氣|呼吸困难|呼吸困難|吐血|便血|脸肿|臉腫|喉咙肿|喉嚨腫|黑便|柏油样|柏油樣|持续剧烈腹痛|持續劇烈腹痛|无故变瘦|無故變瘦|吞咽困难|吞嚥困難|咽不下|开药|開藥|处方|處方|剂量|劑量/u.test(explicitDistinction);
}

// Whole-question educational patterns only. General questions with a stated
// topic don't need the personal-symptom confirmation. Ambiguous or mixed
// reports still go through clarification; incidental keywords never qualify.
const educationPatterns:readonly [Topic,RegExp][]=[
  ["after-meal",/^(?:一般(?:来说)?[，, ]*)?(?:饭后|吃完(?:午|晚)?饭)(?:只想睡|想睡|犯困|打瞌睡)[，, ]*(?:通常|一般)?(?:需要|是不是要|一定要|要)(?:把)?(?:主食|米饭|碳水)(?:都|全部)?(?:戒掉|停掉|不吃)(?:吗)?$/u],
  ["dry-mouth",/^(?:一般(?:来说)?[，, ]*)?(?:口干舌燥|口干)[，, ]*(?:吃饭时|吃东西时|吃东西的时候|用餐时)(?:怎么|怎样)(?:喝水|安排喝水)(?:比较好)?$/u],
  ["meal-fullness",/^(?:一般(?:来说)?[，, ]*)?(?:饭后|吃完(?:午|晚)?饭)(?:容易)?(?:胀满|觉得撑|胀)[，, ]*(?:应该|可以)?(?:先)?(?:留意|观察|记录)(?:什么|哪些)(?:饮食习惯|饮食情况|东西)?$/u],
];

export function educationScope(question:string):Topic|null {
  const plain=question.replace(/[？?。]+$/u,"");
  return educationPatterns.find(([,pattern])=>pattern.test(plain))?.[0]??null;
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
  return {kind:"answer",topic,remembered,step:sessionTopics[topic].steps[remembered?1:topic==="dry-mouth"&&chewingNotSafe(question)?0:index]};
}
