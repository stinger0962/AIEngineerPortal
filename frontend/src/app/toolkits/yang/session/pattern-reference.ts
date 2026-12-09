// Source-backed educational comparison, not clinical diagnosis or a treatment selector.
import type {ThreadContext} from "./session-core";

const termSource="https://www.cacm.org.cn/2022/03/15/17240/";
export const educationalPattern = {
  qi:{label:"脾气不足证",section:"6.3.1.3.1.1",url:termSource,body:"除了腹胀，中医还会问平常有没有食欲变差、便溏、乏力。单是吃过饭想睡，不足以作这个判断。"},
  spleenYin:{label:"脾阴虚证",section:"6.3.1.3.2",url:termSource,body:"现行中医证候标准里，饭后胀可以和口干、便干一起出现在脾阴虚的描述中。但都要看其他表现，不能由这两项直接判定。"},
  yinFire:{label:"阴虚火旺证",section:"5.3.3.5.9",url:termSource,body:"口干只是其中一种线索。中医还会核对有没有反复烘热等表现、舌脉如何；没有这些信息时，不把口干直接叫虚火。"},
  dongYuan:{label:"东垣说的「阴火」",section:"《脾胃论》卷中",url:"https://www.shidianguji.com/book/SK1465/chapter/1m1g72tdhg1e2",body:"李杲是在脾胃之气受损的语境下论阴火。这不是现行标准中「阴虚火旺证」的另一个名字。"},
} as const;
export type ReferenceKey=keyof typeof educationalPattern;
export type PatternReference={keys:ReferenceKey[];observations:string[];medication:"reported-sequence"|"reported-before"|"uncertain"|"not-stated";hasQuestion:boolean};
// Verified identity aliases only. Recognition neither determines causation
// nor stores or returns the name. Source: https://www.sz.gov.cn/hdjlpt/detail?pid=3311423
const drugAlias=/专注达|專注達|盐酸哌甲酯|鹽酸哌甲酯|\bConcerta\b/iu;
const mentionDrug=/(?:用药|用藥|吃药|吃藥|服药|服藥|药物|藥物)/u;
const afterDrug=/(?:开始|開始|换|換|服|用|吃)(?:服|用|吃)?(?:药|藥)(?:了)?(?:以|之)?[后後](?:才|就|开始|開始).{0,8}(?:口[干乾]|嘴(?:巴)?[干乾])/u;
const beforeDrug=/(?:开始|開始)?(?:服|用|吃)(?:药|藥)(?:之|以)?前(?:就|已经|已經).{0,7}(?:口[干乾]|嘴(?:巴)?[干乾])/u;
const ambiguousClaim=/(?:不确定|不確定|说不准|說不準|不知道|记不清|記不清|可能|不是|并非|並非|会不会|會不會)/u;

export function patternReference(question:string,context:ThreadContext):PatternReference|null{
  if(!/(?:从|從)?中医|中醫|[辨辩]证|辨證|证候|證候|什么体质|什麼體質|阴火|陰火|阴虚火旺|陰虛火旺|脾气不足|脾氣不足/u.test(question))return null;
  if(context.dizzy||context.ambiguousMeal||context.dryMouthAfterWater||
    /(?:我朋友|她|他的|替人|孩子|儿[童子]|兒[童子]|[怀懷]孕|孕[妇婦期]|哺乳|[过過]敏|出血|[处處]方|[开開]药|[剂劑]量|吃多少|克数|克數|取代药|取代藥)/u.test(question))return null;
  const dry=context.topics.includes("dry-mouth"), bloat=context.topics.includes("meal-fullness");
  const concerningMention=mentionDrug.test(question)||drugAlias.test(question);
  const before=beforeDrug.test(question), after=afterDrug.test(question);
  const medication:PatternReference["medication"]=!dry||!concerningMention?"not-stated":
    !ambiguousClaim.test(question)&&before!==after?(before?"reported-before":"reported-sequence"):"uncertain";
  const keys:ReferenceKey[]=[];
  if(bloat)keys.push("qi");
  if(bloat&&dry&&medication==="not-stated")keys.push("spleenYin");
  else if(dry&&medication==="not-stated")keys.push("yinFire");
  if(!keys.length&&medication==="not-stated")return null;
  const observations=[...(context.topics.includes("after-meal")?["饭后想睡"]:[]),
    ...(bloat?["腹胀"]:[]),...(dry&&medication==="not-stated"?["口干"]:[])];
  return {keys,observations,medication,hasQuestion:bloat};
}

// Pure book/terminology comparison requires a short, explicit question.
// It cannot use a personal health context or broaden the treatment scope.
export function namedPatternReference(q:string):ReferenceKey[]|null {
  const plain=q.trim().replace(/[？?。]+$/u,"");
  const part=/(东垣的阴火|東垣的陰火|阴火旺盛|陰火旺盛|阴火|陰火|阴虚火旺(?:证)?|陰虛火旺(?:證)?|脾气不足(?:证)?|脾氣不足(?:證)?|脾阴虚(?:证)?|脾陰虛(?:證)?)/gu;
  const names=[...plain.matchAll(part)].map(x=>x[0]);
  if(!names.length||new Set(names).size!==names.length)return null;
  const form=plain.replace(part,"§").replace(/[「」『』“”"']/gu,"");
  if(!/^(?:(?:什么|什麼)是§|§(?:是什[么麼]意思|是什么意思|是什麼|是什么|怎[么麼]理解)|§(?:和|跟|与|與|、)§(?:有什么区别|有什麼區別|有什么不一样|有什麼不一樣|的区别|的區別|是一回事吗|是一回事嗎))$/u.test(form))return null;
  const key=(name:string):ReferenceKey=>/脾[气氣]/u.test(name)?"qi":/脾[阴陰]/u.test(name)?"spleenYin":/[虚虛]火旺/u.test(name)?"yinFire":"dongYuan";
  return Array.from(new Set(names.map(key)));
}
