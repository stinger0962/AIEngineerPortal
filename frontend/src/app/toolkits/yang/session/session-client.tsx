"use client";

import {useEffect,useRef,useState} from "react";
import {wellnessTopics} from "../lab/consult/topics";
import {normalizeQuestion,parseMemory,sessionKey,type Result,type SessionMemory,type Topic} from "./session-core";

type Turn={question:string;result:Result};
const emptyNotice="仅在本机用虚构内容试跑。聊天文字不会保存；确认后仅保存主题和预设观察。";
export default function SessionClient(){
  const [draft,setDraft]=useState("");
  const [turns,setTurns]=useState<Turn[]>([]);
  const [memory,setMemory]=useState<SessionMemory>({});
  const [confirmed,setConfirmed]=useState<Topic|null>(null);
  const [clarification,setClarification]=useState<{question:string; from:Topic|null}|null>(null);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const latest=useRef<HTMLElement>(null);
  const pending=useRef(false);

  useEffect(()=>{try{setMemory(parseMemory(localStorage.getItem(sessionKey)));}catch{}},[]);
  useEffect(()=>{if(turns.length)latest.current?.focus();},[turns]);
  async function send(raw:string,topic:Topic|null,continuation=false){
    const question=normalizeQuestion(raw);
    if(!question||pending.current)return;
    pending.current=true;
    setBusy(true);
    setClarification(null);
    setDraft("");
    setNotice("");
    let result:Result={kind:"unavailable"};
    try {
      const r=await fetch("/toolkits/yang/session/answer",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({question,confirmed:topic,memory}),cache:"no-store",signal:AbortSignal.timeout(27000)});
      if(r.ok)result=await r.json() as Result;
    } catch {}
    setTurns(old=>{
      if (continuation && old.at(-1)?.question===question && old.at(-1)?.result.kind==="clarify")
        return [...old.slice(0,-1),{question,result}];
      return [...old.slice(-11),{question,result}];
    });
    if(result.kind==="clarify" && !continuation) setClarification({question,from:topic});
    if(result.kind==="answer")setConfirmed(result.topic);
    else if(result.kind==="outside" || result.kind==="driving" || (continuation && result.kind==="clarify"))setConfirmed(null);
    setBusy(false);
    pending.current=false;
  }

  function remember(next?:SessionMemory){
    try {
      if(next)localStorage.setItem(sessionKey,JSON.stringify(next));
      else localStorage.removeItem(sessionKey);
      setMemory(next??{});
      setNotice(next?"已记住。重新打开也可以继续使用这条记忆。":"已删除会话记忆。");
    } catch {setNotice("这个浏览器没有保存更改。");}
  }

  const topic=confirmed??memory.lastTopic;
  return <>
    <p className="px-1 text-sm leading-6 text-[#355342]">{emptyNotice}</p>
    <section aria-label="对话" className="space-y-4">
      {turns.map(({question,result},index)=><article key={index} ref={index===turns.length-1?latest:undefined} tabIndex={-1}
        className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6">
        <p className="break-words rounded-xl bg-[#eff5ed] px-3 py-2">你：{question}</p>
        {result.kind==="answer"? <>
          <p className="font-semibold">可以先试一件事</p>
          {result.remembered && <p className="text-[#355342]">这次参考了你记下的「午餐减量后困倦没明显变化」。</p>}
          <p>{result.step}</p>
          <p className="rounded-lg bg-[#f2f6ef] px-3 py-2">{wellnessTopics[result.topic].boundary}</p>
          <a className="inline-flex min-h-11 items-center underline" href={wellnessTopics[result.topic].source.href}>{wellnessTopics[result.topic].source.title}</a>
        </> : result.kind==="driving" ? <>
          <p className="font-semibold">困了就别开车。</p>
          <p>如果已经在路上，请到安全地点停车休息或换人开。不要靠吃东西硬撑。</p>
          <a className="inline-flex min-h-11 items-center underline" href="https://www.nhtsa.gov/risky-driving/drowsy-driving">美国公路交通安全管理局：避免疲劳驾驶</a>
        </> : <p>{result.kind==="clarify" ? "先确认范围：是单纯想睡，还是只想了解口干时的饮食和生活习惯？如果有头晕或快晕倒，不适合在这里问食疗。"
          : result.kind==="outside" ? "这条超出演示范围，我不会给食疗建议。如果突然严重不适、快晕倒或呼吸困难，请及时寻求医疗帮助。"
          : "本地模型这次没能给出可用的回答，可以再试一次。"}</p>}
      </article>)}
    </section>
    {clarification && !busy && !draft.trim() && <div className="flex flex-wrap gap-2">
      {clarification.from!=="after-meal" && <button type="button" onClick={()=>void send(clarification.question,"after-meal",true)}
        className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">只是饭后想睡，不头晕</button>}
      {clarification.from!=="dry-mouth" && <button type="button" onClick={()=>void send(clarification.question,"dry-mouth",true)}
        className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">只想聊口干</button>}
    </div>}
    <form onSubmit={event=>{event.preventDefault();void send(draft,confirmed??null);}} className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4">
      <label htmlFor="yang-session-question" className="font-semibold">你的问题</label>
      {confirmed && <button type="button" onClick={()=>setConfirmed(null)} className="ml-3 min-h-11 underline">切换话题</button>}
      <textarea id="yang-session-question" value={draft} autoComplete="off" spellCheck={false} maxLength={320} rows={2}
        onChange={event=>setDraft(event.target.value)} placeholder="例如：午饭吃完就想睡，平时可以怎么调整？"
        className="block w-full rounded-xl border border-[#a7b9a2] p-3 text-base"/>
      <button type="submit" disabled={busy||!normalizeQuestion(draft)} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 font-semibold text-white disabled:opacity-55">{busy?"正在回答…":"发送"}</button>
    </form>
    <section aria-label="会话记忆" className="space-y-2 rounded-2xl border border-[#d5e1d1] p-4 text-sm">
      <h2 className="text-lg font-semibold">会话记忆</h2>
      <p>{memory.lastTopic ? "已记住话题："+wellnessTopics[memory.lastTopic].title : "还没有保存的话题"}</p>
      {memory.mealTried && <p>已记住：午餐减量后困倦没明显变化。</p>}
      <div className="flex flex-wrap gap-2">
        {!!confirmed && <button type="button" disabled={busy} onClick={()=>remember({...memory,lastTopic:confirmed})} className="min-h-11 rounded-xl border px-3">记住这个话题</button>}
        {topic==="after-meal" && <button type="button" disabled={busy} onClick={()=>remember({lastTopic:"after-meal",mealTried:true})} className="min-h-11 rounded-xl border px-3">记住：少吃一点还是困</button>}
        {memory.lastTopic && !confirmed && <button type="button" disabled={busy} onClick={()=>setConfirmed(memory.lastTopic??null)} className="min-h-11 rounded-xl border px-3">继续保存的话题</button>}
        {(memory.lastTopic||memory.mealTried) && <button type="button" disabled={busy} onClick={()=>remember()} className="min-h-11 px-3 underline">删除会话记忆</button>}
      </div>
      <p role="status">{notice}</p>
    </section>
  </>;
}
