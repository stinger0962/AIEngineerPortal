export type GuidedState={stage:"amount"|"stool"|"energy";facts:Partial<Record<"amount"|"stool"|"energy",string>>;repair?:"asked"};
export type GuidedQuestion={kind:"guided-question";session:GuidedState;question:string;note?:string};
export type GuidedResult=GuidedQuestion
  |{kind:"guided-summary";lines:string[];boundary:string;evidence:{label:string;section:string;url:string}[]};
export function beginGuided(question?:string):GuidedResult;
export function advanceGuided(input:unknown,question:string):GuidedResult|null;
export function normalizeGuided(input:unknown):GuidedState|null;
export function normalizeShortGuidedReply(value:unknown):string|null;
