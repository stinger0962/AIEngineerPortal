import { isTopic, type SessionMemory, type Topic } from "./session-core.ts";

export const sessionsKey="yang-local-sessions-v2";
const MAX_SESSIONS=12;
export type SavedSession={id:string;revision:number;topic:Topic;mealTried?:true};
export type Change={kind:"create";id:string;memory:SessionMemory} |
  {kind:"update";id:string;expected:number;memory:SessionMemory} |
  {kind:"delete";id:string;expected:number};

const validId=(id:unknown):id is string=>typeof id==="string" && /^[a-f0-9-]{36}$/u.test(id);
const revision=(value:unknown)=>Number.isSafeInteger(value) && (value as number)>0 && (value as number)<Number.MAX_SAFE_INTEGER;

export function readSessions(raw:string|null):SavedSession[]{
  if(!raw || raw.length>4096)return [];
  try{
    const list:unknown=JSON.parse(raw);
    if(!Array.isArray(list)||list.length>MAX_SESSIONS)return [];
    const unique=new Set<string>();
    const clean:SavedSession[]=[];
    for(const item of list){
      if(!item||!validId(item.id)||!isTopic(item.topic)||!revision(item.revision)||unique.has(item.id))continue;
      unique.add(item.id);
      clean.push({id:item.id,topic:item.topic,revision:item.revision,...(item.mealTried===true?{mealTried:true as const}:{})});
    }
    return clean;
  } catch {return [];}
}

export function sessionMemory(entry?:SavedSession):SessionMemory {
  return entry ? {lastTopic:entry.topic,...(entry.mealTried===true?{mealTried:true as const}:{})} : {};
}

export function changeSessions(list:SavedSession[],change:Change):SavedSession[]|null {
  if(!validId(change.id))return null;
  const old=list.find(x=>x.id===change.id);
  if(change.kind==="create"){
    if(old||list.length>=MAX_SESSIONS||!isTopic(change.memory.lastTopic))return null;
    return [{id:change.id,revision:1,topic:change.memory.lastTopic,...(change.memory.mealTried===true?{mealTried:true as const}:{})},...list];
  }
  if(!old||change.expected!==old.revision)return null;
  if(change.kind==="delete")return list.filter(x=>x.id!==change.id);
  if(!isTopic(change.memory.lastTopic)||!revision(old.revision+1))return null;
  return [{id:old.id,revision:old.revision+1,topic:change.memory.lastTopic,...(change.memory.mealTried===true?{mealTried:true as const}:{})},
    ...list.filter(x=>x.id!==old.id)];
}
