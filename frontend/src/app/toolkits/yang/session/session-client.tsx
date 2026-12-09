"use client";

import {useEffect,useRef,useState} from "react";
import {citedTopic,classicalFollowup,classicalOriginSummary,parallelClassicalSource,normalizeQuestion,offersMealMemory,readingExplanations,sessionTopics,sourceLimits,type Result,type SessionMemory,type Topic} from "./session-core";
import {changeSessions,readSessions,sessionMemory,sessionsKey,type Change,type SavedSession} from "./session-store";

type Turn={question:string;result:Result;requestTopic:Topic|null;continuation:boolean;requestCitation:Topic|null;requestRevision:number};
const emptyNotice="仅在本机用虚构内容试跑。聊天文字不会保存；确认后仅保存主题和预设观察。";
export default function SessionClient({released=false}:{released?:boolean}){
  const [draft,setDraft]=useState("");
  const [turns,setTurns]=useState<Turn[]>([]);
  const [sessions,setSessions]=useState<SavedSession[]>([]);
  const [activeId,setActiveId]=useState<string|null>(null);
  const [confirmed,setConfirmed]=useState<Topic|null>(null);
  const [clarification,setClarification]=useState<{question:string; from:Topic|null}|null>(null);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [saving,setSaving]=useState(false);
  const [hiddenOffer,setHiddenOffer]=useState<Turn|null>(null);
  const latest=useRef<HTMLElement>(null);
  const pending=useRef(false);
  const visibleCitation=useRef<Topic|null>(null);

  const revision=useRef(0);
  const active=sessions.find(item=>item.id===activeId);
  const memory=sessionMemory(active);

  function open(entry?:SavedSession){
    revision.current++;
    visibleCitation.current=null;
    setActiveId(entry?.id??null);
    setTurns([]);
    setHiddenOffer(null);
    setConfirmed(entry?.topic??null);
    setClarification(null);
    setDraft("");
    setNotice(entry?"已恢复这段会话的记忆。":"");
  }

  useEffect(()=>{
    const read=()=>{
      try{setSessions(readSessions(localStorage.getItem(sessionsKey)));}catch{}
    };
    const changed=(event:StorageEvent)=>{
      if(event.storageArea!==localStorage || (event.key!==sessionsKey&&event.key!==null))return;
      const current=readSessions(localStorage.getItem(sessionsKey));
      const before=readSessions(event.oldValue).find(item=>item.id===activeId);
      const after=current.find(item=>item.id===activeId);
      if(activeId && !after) {open();setNotice("这段会话已在另一标签页删除。");}
      else if(activeId && before?.revision!==after?.revision){revision.current++;visibleCitation.current=null;setClarification(null);}
      setSessions(current);
    };
    read();
    window.addEventListener("storage",changed);
    return ()=>window.removeEventListener("storage",changed);
  },[activeId]);
  useEffect(()=>{if(turns.length)latest.current?.focus();},[turns]);
  async function send(raw:string,topic:Topic|null,continuation=false,retry?:Turn){
    const question=normalizeQuestion(raw);
    if(!question||pending.current||saving||(retry&&retry.requestRevision!==revision.current))return;
    const requestRevision=revision.current;
    const requestCitation=retry?retry.requestCitation:visibleCitation.current;
    pending.current=true;
    setBusy(true);
    setClarification(null);
    if(!retry)setDraft("");
    setNotice("");
    let result:Result={kind:"unavailable"};
    try {
      const payload=classicalFollowup(question) ? {question,cited:requestCitation} : {question,confirmed:topic,memory};
      const r=await fetch("/toolkits/yang/session/answer",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify(payload),cache:"no-store",signal:AbortSignal.timeout(27000)});
      if(r.ok)result=await r.json() as Result;
    } catch {}
    setBusy(false);
    pending.current=false;
    if(requestRevision!==revision.current)return;
    visibleCitation.current=citedTopic(result);
    setTurns(old=>{
      const latest=old.at(-1);
      const turn={question,result,requestTopic:topic,continuation,requestCitation,requestRevision};
      if(retry)return latest===retry?[...old.slice(0,-1),turn]:old;
      if(continuation && latest?.question===question && latest.result.kind==="clarify")
        return [...old.slice(0,-1),turn];
      return [...old.slice(-11),turn];
    });
    if(result.kind==="clarify" && !continuation) setClarification({question,from:topic});
    if(result.kind==="answer")setConfirmed(result.topic);
    else if(result.kind==="outside" || result.kind==="meal-dizziness" || result.kind==="source-limit" || result.kind==="source-reading" || result.kind==="source-clarify" || result.kind==="driving" || (continuation && result.kind==="clarify"))setConfirmed(null);
  }

  async function remember(next?:SessionMemory){
    if(saving||pending.current||(!next&&!active))return;
    setSaving(true);
    try {
      // On a supported local browser all editing tabs use one lock. A stale
      // editor still needs the expected revision, so deletion cannot restore it.
      if(!navigator.locks) {setNotice("这个浏览器无法安全地保存会话。");return;}
      const change:Change=next ? active
        ? {kind:"update",id:active.id,expected:active.revision,memory:next}
        : {kind:"create",id:crypto.randomUUID(),memory:next}
        : {kind:"delete",id:active!.id,expected:active!.revision};
      await navigator.locks.request(sessionsKey,()=>{
        const existing=readSessions(localStorage.getItem(sessionsKey));
        const result=changeSessions(existing,change);
        if(!result){
          setSessions(existing);
          if(active && !existing.some(item=>item.id===active.id))open();
          setNotice("没有保存这次更改：会话已变更，或保存数量已满。");
          return;
        }
        if(result.length)localStorage.setItem(sessionsKey,JSON.stringify(result));
        else localStorage.removeItem(sessionsKey);
        setSessions(result);
        if(next){setActiveId(change.id);setNotice("已保存这段会话的记忆。");}
        else{open();setNotice("已删除这段会话。");}
      });
    } catch {setNotice("这个浏览器没有保存更改。");}
    finally{setSaving(false);}
  }

  const topic=confirmed??memory.lastTopic;
  const last=turns.at(-1);
  const offer=last && last!==hiddenOffer && !busy && offersMealMemory(last.question,last.result,memory);
  return <>
    <p className="px-1 text-sm leading-6 text-[#355342]">{released?"你的问题只在 Portal 自有服务器上处理，不发送给第三方模型。聊天文字不保存；确认后仅在这个浏览器保存话题和预设观察。请勿输入姓名、联系方式或病历。":emptyNotice}</p>
    <section aria-label="对话" className="space-y-4">
      {turns.map((turn,index)=>{const {question,result}=turn;return <article key={index} ref={index===turns.length-1?latest:undefined} tabIndex={-1}
        className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6">
        <p className="break-words rounded-xl bg-[#eff5ed] px-3 py-2">你：{question}</p>
        {result.kind==="answer"? <>
          <p className="font-semibold">可以先试一件事</p>
          {result.remembered && <p className="text-[#355342]">这次参考了你记下的「午餐减量后困倦没明显变化」。</p>}
          <p>{result.step}</p>
          {offer && index===turns.length-1 && <div className="space-y-2 rounded-xl border border-[#d5e1d1] p-3">
            <p>下次要记住「午餐减量后还是困」吗？只保存这条观察，不保存你写的原话。</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={saving} onClick={()=>void remember({lastTopic:"after-meal",mealTried:true})}
                className="min-h-11 rounded-xl border px-3">保存这条记忆</button>
              <button type="button" disabled={saving} onClick={()=>setHiddenOffer(last??null)}
                className="min-h-11 px-3 underline">不用记</button>
            </div>
          </div>}
          <p className="rounded-lg bg-[#f2f6ef] px-3 py-2">{sessionTopics[result.topic].boundary}</p>
          <p className="text-[#355342]">古籍原文：<q>{sessionTopics[result.topic].excerpt}</q></p>
          <a className="inline-flex min-h-11 items-center underline" href={sessionTopics[result.topic].source.href}>{sessionTopics[result.topic].source.title}</a>
        </> : result.kind==="source-reading" ? <>
          <p>{result.reading==="explain"?readingExplanations[result.topic]:result.reading==="origin"?classicalOriginSummary(result.topic):"这段原文讲的是节制，没有规定具体克数或毫升数。"}</p>
          <p className="text-[#355342]">古籍原文：<q>{sessionTopics[result.topic].excerpt}</q></p>
          <a className="inline-flex min-h-11 items-center underline" href={sessionTopics[result.topic].source.href}>{sessionTopics[result.topic].source.title}</a>
          {result.reading==="origin" && result.topic===parallelClassicalSource.topic &&
            <a className="ml-3 inline-flex min-h-11 items-center underline" href={parallelClassicalSource.href}>{parallelClassicalSource.title}</a>}
        </> : result.kind==="source-limit" ? <>
          <p>{sourceLimits[result.topic]}</p>
          <p className="text-[#355342]">古籍原文：<q>{sessionTopics[result.topic].excerpt}</q></p>
          <a className="inline-flex min-h-11 items-center underline" href={sessionTopics[result.topic].source.href}>{sessionTopics[result.topic].source.title}</a>
        </> : result.kind==="meal-dizziness" ? <>
          <p className="font-semibold">你说的是「晕」，不能当成只是想睡。</p>
          <p>单凭这种感觉不能判断血糖是否波动，古籍里的饮食有节也不能用来解释它。先不套体质，也不推荐食疗。反复出现或明显加重，别只当作饭后犯困处理。</p>
        </> : result.kind==="driving" ? <>
          <p className="font-semibold">困了就别开车。</p>
          <p>如果已经在路上，请到安全地点停车休息或换人开。不要靠吃东西硬撑。</p>
        </> : <p>{result.kind==="clarify" ? "先确认你这次想聊哪一类：饭后单纯想睡、口干，还是饭后胀满？"
          : result.kind==="source-clarify" ? "这段对话里没有能对应的上一条引文。贴上你想问的那一句，我再按原文解释。"
          : result.kind==="outside" ? "这条超出演示范围，我不会给食疗建议。如果突然严重不适、快晕倒、呼吸困难、吐血或有黑色柏油样便，请及时寻求医疗帮助。"
          : "本地模型这次没能给出可用的回答。你可以重试，不用重新输入。"}</p>}
        {(result.kind==="outside"||result.kind==="meal-dizziness") && result.alsoDriving &&
          <p className="font-semibold">现在不要开车。如果已经在路上，请在安全地点停车或换人开。</p>}
        {result.kind==="unavailable" && index===turns.length-1 && turn.requestRevision===revision.current && !draft.trim() &&
          <button type="button" disabled={busy||saving} className="min-h-11 rounded-xl border px-3"
            onClick={()=>void send(turn.question,turn.requestTopic,turn.continuation,turn)}>
            {busy?"正在重试…":"重试这条问题"}
          </button>}
      </article>;})}
    </section>
    {clarification && !busy && !draft.trim() && <div className="flex flex-wrap gap-2">
      {clarification.from!=="after-meal" && <button type="button" onClick={()=>void send(clarification.question,"after-meal",true)}
        className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">只是饭后想睡，不头晕</button>}
      {clarification.from!=="dry-mouth" && <button type="button" onClick={()=>void send(clarification.question,"dry-mouth",true)}
        className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">只想聊口干</button>}
      {clarification.from!=="meal-fullness" && <button type="button" onClick={()=>void send(clarification.question,"meal-fullness",true)}
        className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">只想聊饭后胀满</button>}
    </div>}
    <form onSubmit={event=>{event.preventDefault();void send(draft,confirmed??null);}} className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4">
      <label htmlFor="yang-session-question" className="font-semibold">你的问题</label>
      {confirmed && <button type="button" disabled={busy||saving} onClick={()=>{revision.current++;setConfirmed(null);visibleCitation.current=null;}} className="ml-3 min-h-11 underline">切换话题</button>}
      <textarea id="yang-session-question" value={draft} autoComplete="off" spellCheck={false} maxLength={320} rows={2}
        onChange={event=>setDraft(event.target.value)} placeholder="例如：午饭吃完就想睡，平时可以怎么调整？"
        className="block w-full rounded-xl border border-[#a7b9a2] p-3 text-base"/>
      <button type="submit" disabled={busy||saving||!normalizeQuestion(draft)} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 font-semibold text-white disabled:opacity-55">{busy?"正在回答…":"发送"}</button>
    </form>
    <section aria-label="会话记忆" className="space-y-2 rounded-2xl border border-[#d5e1d1] p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">会话记忆</h2>
        <button type="button" disabled={busy||saving} onClick={()=>open()} className="min-h-11 px-3 underline">新对话</button>
      </div>
      {sessions.length>0 && <ul aria-label="已保存的会话" className="flex flex-wrap gap-2">
        {sessions.map(entry=><li key={entry.id}>
          <button type="button" aria-pressed={activeId===entry.id} disabled={busy||saving||activeId===entry.id}
            onClick={()=>open(entry)} className="min-h-11 rounded-xl border px-3 text-left aria-pressed:bg-[#e7efe3]">
            {sessionTopics[entry.topic].title}{entry.mealTried?" · 已记录一次尝试":""}
          </button>
        </li>)}
      </ul>}
      <p>{memory.lastTopic ? "已记住话题："+sessionTopics[memory.lastTopic].title : "还没有保存的话题"}</p>
      {memory.mealTried && <p>已记住：午餐减量后困倦没明显变化。</p>}
      <div className="flex flex-wrap gap-2">
        {!!confirmed && <button type="button" disabled={busy||saving} onClick={()=>void remember({...memory,lastTopic:confirmed})} className="min-h-11 rounded-xl border px-3">记住这个话题</button>}
        {topic==="after-meal" && <button type="button" disabled={busy||saving} onClick={()=>void remember({lastTopic:"after-meal",mealTried:true})} className="min-h-11 rounded-xl border px-3">记住：少吃一点还是困</button>}
        {(memory.lastTopic||memory.mealTried) && <button type="button" disabled={busy||saving} onClick={()=>void remember()} className="min-h-11 px-3 underline">删除当前会话</button>}
      </div>
      <p role="status">{notice}</p>
    </section>
  </>;
}
