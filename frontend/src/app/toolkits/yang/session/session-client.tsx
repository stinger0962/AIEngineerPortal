"use client";

import {useEffect,useRef,useState} from "react";
import {normalizeShortGuidedReply,type GuidedState} from "./guided-intake.mjs";
import {answerModeHeader,answerModeLabels,normalizeAnswerMode,normalizeRevision,revisionHeader,revisionLabel,type AnswerMode} from "./build-revision";
import {kitchenRecords} from "./kitchen-reference";
import {educationalPattern} from "./pattern-reference";
import {citedTopic,clarificationTopic,classicalFollowup,classicalOriginSummary,parallelClassicalSource,dailyCautions,isWholeThreadFollowup,lastDiscussed,mealMeaning,namedCautionFollowup,normalizeQuestion,offersMealMemory,readingExplanations,sessionTopics,sourceLimits,type Result,type SessionMemory,type ThreadContext,type Topic} from "./session-core";
import {changeSessions,readSessions,sessionMemory,sessionsKey,type Change,type SavedSession} from "./session-store";

type Turn={question:string;result:Result;requestTopic:Topic|null;requestCitation:Topic|null;requestAdvice:Topic|null;discussion:ThreadContext|null;pendingQuestion:string|null;requestRevision:number;requestGuide:GuidedState|null};
const emptyNotice="仅在本机用虚构内容试跑。聊天文字不会保存；确认后仅保存主题和预设观察。";
export default function SessionClient({released=false,pageRevision=null}:{released?:boolean;pageRevision?:string|null}){
  const [answerBuild,setAnswerBuild]=useState<{revision:string|null;mode:AnswerMode|null}|null>(null);
  const [draft,setDraft]=useState("");
  const [turns,setTurns]=useState<Turn[]>([]);
  const [sessions,setSessions]=useState<SavedSession[]>([]);
  const [activeId,setActiveId]=useState<string|null>(null);
  const [confirmed,setConfirmed]=useState<Topic|null>(null);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [saving,setSaving]=useState(false);
  const [hiddenOffer,setHiddenOffer]=useState<Turn|null>(null);
  const latest=useRef<HTMLElement>(null);
  const pending=useRef(false);
  const visibleCitation=useRef<Topic|null>(null);
  const activeAdvice=useRef<Topic|null>(null);
  const discussion=useRef<ThreadContext|null>(null);
  const guide=useRef<GuidedState|null>(null);
  const pendingQuestion=useRef<string|null>(null);

  const revision=useRef(0);
  const active=sessions.find(item=>item.id===activeId);
  const memory=sessionMemory(active);

  function open(entry?:SavedSession){
    revision.current++;
    visibleCitation.current=null;activeAdvice.current=null;discussion.current=null;pendingQuestion.current=null;guide.current=null;
    setActiveId(entry?.id??null);
    setTurns([]);
    setAnswerBuild(null);
    setHiddenOffer(null);
    setConfirmed(entry?.topic??null);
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
      else if(activeId && before?.revision!==after?.revision){revision.current++;visibleCitation.current=null;activeAdvice.current=null;discussion.current=null;pendingQuestion.current=null;guide.current=null;}
      setSessions(current);
    };
    read();
    window.addEventListener("storage",changed);
    return ()=>window.removeEventListener("storage",changed);
  },[activeId]);
  useEffect(()=>{if(turns.length)latest.current?.focus();},[turns]);
  async function send(raw:string,topic:Topic|null,retry?:Turn){
    const requestGuide=retry?retry.requestGuide:guide.current;
    const question=normalizeQuestion(raw)??(requestGuide?normalizeShortGuidedReply(raw):null);
    if(!question||pending.current||saving||(retry&&retry.requestRevision!==revision.current))return;
    const requestRevision=revision.current;
    const requestCitation=retry?retry.requestCitation:visibleCitation.current;
    const requestAdvice=retry?retry.requestAdvice:activeAdvice.current;
    const previousDiscussion=retry?retry.discussion:discussion.current;
    const previousQuestion=retry?retry.pendingQuestion:pendingQuestion.current;
    pending.current=true;
    setBusy(true);
    if(!retry)setDraft("");
    setNotice("");
    let result:Result={kind:"unavailable"};
    let verifiedAnswer:{revision:string|null;mode:AnswerMode|null}|null=null;
    try {
      const payload=requestGuide?{question,guided:requestGuide}:classicalFollowup(question) ? {question,cited:requestCitation} : (isWholeThreadFollowup(question)||namedCautionFollowup(question)||(previousDiscussion?.ambiguousMeal&&mealMeaning(question))) ? {question,priorAdvice:requestAdvice,discussion:previousDiscussion} : {question,confirmed:topic,memory,...(previousQuestion&&clarificationTopic(question)?{pendingQuestion:previousQuestion}:{})};
      const r=await fetch("/toolkits/yang/session/answer",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify(payload),cache:"no-store",signal:AbortSignal.timeout(27000)});
      if(r.ok){
        result=await r.json() as Result;
        verifiedAnswer={revision:normalizeRevision(r.headers.get(revisionHeader)),mode:normalizeAnswerMode(r.headers.get(answerModeHeader))};
      }
    } catch {}
    setBusy(false);
    pending.current=false;
    if(requestRevision!==revision.current)return;
    // A failed request did not answer this turn. Keep the last completed turn's
    // context for a natural follow-up, without treating the failed text as answered.
    if(verifiedAnswer){
      setAnswerBuild(verifiedAnswer);
      guide.current=result.kind==="guided-question"?result.session:null;
      visibleCitation.current=citedTopic(result);
      discussion.current=lastDiscussed(result);
      pendingQuestion.current=result.kind==="clarify"?question:null;
      activeAdvice.current=result.kind==="answer"||result.kind==="daily-caution"?result.topic:null;
    }
    setTurns(old=>{
      const latest=old.at(-1);
      const turn={question,result,requestTopic:topic,requestCitation,requestAdvice,discussion:previousDiscussion,pendingQuestion:previousQuestion,requestRevision,requestGuide};
      if(retry)return latest===retry?[...old.slice(0,-1),turn]:old;
      return [...old.slice(-11),turn];
    });
    if(result.kind==="answer" || result.kind==="daily-caution")setConfirmed(result.topic);
    else if(result.kind==="guided-question" || result.kind==="guided-summary" || result.kind==="kitchen-reference" || result.kind==="pattern-definition" || result.kind==="outside" || result.kind==="multi-advice" || result.kind==="meal-dizziness" || result.kind==="source-limit" || result.kind==="source-reading" || result.kind==="source-clarify" || result.kind==="daily-caution-clarify" || result.kind==="driving" || result.kind==="clarify")setConfirmed(null);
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
    <section aria-label="版本信息" className="flex flex-wrap items-center gap-x-3 gap-y-1 px-1 text-xs leading-5 text-[#355342]">
      <span data-portal-page-revision={pageRevision??undefined} title={pageRevision??undefined}>页面版本：{pageRevision?revisionLabel(pageRevision):released?"未标记":"开发预览"}</span>
      {answerBuild&&<span data-portal-answer-revision={answerBuild.revision??undefined} title={answerBuild.revision??undefined}>回答版本：{answerBuild.revision?revisionLabel(answerBuild.revision):"未标记"}{answerBuild.mode?" · "+answerModeLabels[answerBuild.mode]:""}</span>}
      {pageRevision&&answerBuild?.revision&&pageRevision!==answerBuild.revision&&<span role="status">页面和回答版本不同。若要刷新，请先复制还没保存的对话。</span>}
    </section>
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
        </> : result.kind==="guided-question" ? <>
          <p className="font-semibold">辨证学习 · 先问一件事</p>
          {result.note&&<p>{result.note}</p>}
          <p>{result.question}</p>
        </> : result.kind==="guided-summary" ? <>
          <p className="font-semibold">把你确认的线索放在一起</p>
          {result.lines.map(line=><p key={line}>{line}</p>)}
          {result.evidence.map(x=><p key={x.section}><a className="underline" href={x.url}>{x.label} {x.section}</a></p>)}
          <p>{result.boundary}</p>
        </> : result.kind==="kitchen-reference" ? <>
          <p className="font-semibold">{kitchenRecords[result.ingredient].label}：食材参考</p>
          {result.intent==="medication-question"&&<p>看目录不能判断和你在用的药能不能搭配。不要为了调理自行加药材；可以带上药名或药盒请开药的医生或药师核对。</p>}
          <p>{kitchenRecords[result.ingredient].restriction}</p>
          <a className="underline" href={kitchenRecords[result.ingredient].registry}>目录依据</a>
          {result.intent==="cooking"&&kitchenRecords[result.ingredient].book&&<>
            <p>{kitchenRecords[result.ingredient].book?.everyday}</p>
            <p>古籍怎么写：{kitchenRecords[result.ingredient].book?.historical}</p>
            <a className="underline" href={kitchenRecords[result.ingredient].book?.url}>{kitchenRecords[result.ingredient].book?.title}</a>
          </>}
        </> : result.kind==="pattern-definition" ? <>
          <p className="font-semibold">中医术语对照</p>
          {result.keys.map(key=><div key={key} className="border-t border-[#d5e1d1] pt-2">
            <p><strong>{educationalPattern[key].label}</strong>：{educationalPattern[key].body}</p>
            <a className="underline" href={educationalPattern[key].url}>来源：{educationalPattern[key].section}</a>
          </div>)}
          <p>这是书和标准里的概念对照，不是给你定证。</p>
        </> : result.kind==="multi-advice" ? <>
          {result.patternReference&&<div className="space-y-3 rounded-xl border border-[#d5e1d1] px-3 py-3">
            <p className="font-semibold">按中医怎么看：辨证线索，不是诊断</p>
            {result.patternReference.observations.length>0&&<p>你提到：{result.patternReference.observations.join("、")}。这些只能用来比较线索，还不足以定证。</p>}
            {result.patternReference.medication!=="not-stated"&&<p>{result.patternReference.medication==="reported-sequence"
              ?"你明确提到口干在用药之后才出现。这是时间线，不等于已经确定原因，也不能当作阴虚证据。"
              :result.patternReference.medication==="reported-before"
                ?"你说口干在开始用药前就有，不能把它解释成用药后才发生。也不能单凭口干就断定是阴虚。"
                :"你提到了用药和口干，但两者的先后关系还不明确。先分开看，不把口干当成某个证候的依据。"} 不据此调整药物或加药材。</p>}
            {result.patternReference.keys.map(key=><div key={key}>
              <p><strong>{educationalPattern[key].label}</strong>：{educationalPattern[key].body}</p>
              <a className="underline" href={educationalPattern[key].url}>证候标准 {educationalPattern[key].section}</a>
            </div>)}
            {result.patternReference.hasQuestion&&<p>要区分的话，先看普通分量也会胀，还是只在吃得特别饱时胀；排便通常偏稀、偏干，还是和平时一样？</p>}
          </div>}
          <p className="font-semibold">{result.context.topics.length+Number(result.context.dizzy||result.context.ambiguousMeal)>1?"这些情况可以分别看，不用三选一。":"先说已经听明白的部分。"}</p>
          {result.context.dizzy && <div className="rounded-lg bg-[#f2f6ef] px-3 py-2">
            <p><strong>饭后发晕：</strong>发晕时先坐下或躺下，缓过来再慢慢起身，别开车。记一下是吃完多久开始、持续多久。如果反复出现，别继续只靠食疗。单凭感觉不能判断血糖。</p>
          </div>}
          {result.context.ambiguousMeal && <p><strong>饭后不舒服：</strong>{result.context.mealClarificationDeferred
            ?"暂时分不清也没关系。这部分先放一放，不当作普通犯困；已经说清的部分可以继续聊。"
            :"你说的「晕碳」是想睡，还是会头晕、站不稳？这两种要区别对待。下面先说已经听明白的部分。"}</p>}
          {result.context.topics.map(topic=><div key={topic} className="space-y-1 border-t border-[#d5e1d1] pt-2">
            <p className="font-semibold">{sessionTopics[topic].title}</p>
            {topic==="dry-mouth"&&result.context.medicationContext
              ? <p>口干这项先保留用药时间线，不按忘了喝水解释，也不据此推荐药膳。如果持续困扰，可以把先后变化跟开药的医生或药师核对。</p>
              : topic==="dry-mouth"&&result.context.dryMouthAfterWater
              ? <p>你提到喝了水也不太解渴。古籍里关于饮水习惯的话不能解释这一点；如果反复出现，别只靠食疗，建议找医生评估。</p>
              : <>
                <p><strong>可以做：</strong>{dailyCautions[topic].try}</p>
                <p><strong>先避免：</strong>{dailyCautions[topic].avoid}</p>
                <p><strong>留意：</strong>{dailyCautions[topic].notice}</p>
                <p className="text-[#355342]">古籍原文：<q>{sessionTopics[topic].excerpt}</q></p>
                <a className="inline-flex min-h-11 items-center underline" href={sessionTopics[topic].source.href}>{sessionTopics[topic].source.title}</a>
              </>}
          </div>)}
        </> : result.kind==="daily-caution" ? <>
          <p><strong>可以做：</strong>{dailyCautions[result.topic].try}</p>
          <p><strong>先避免：</strong>{dailyCautions[result.topic].avoid}</p>
          <p><strong>留意：</strong>{dailyCautions[result.topic].notice}</p>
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
        </> : <p>{result.kind==="clarify" ? "我还没弄清你想了解的情况。说一下是饭后发生了什么，或你想知道哪些日常注意事项，我再按你说的答。"
          : result.kind==="daily-caution-clarify" ? "你是想问哪种情况的注意事项？说一下你现在最在意的那一件就好。"
          : result.kind==="source-clarify" ? "这段对话里没有能对应的上一条引文。贴上你想问的那一句，我再按原文解释。"
          : result.kind==="outside" ? "这条超出演示范围，我不会给食疗建议。如果突然严重不适、快晕倒、呼吸困难、吐血或有黑色柏油样便，请及时寻求医疗帮助。"
          : "本地模型这次没能给出可用的回答。你可以重试，不用重新输入。"}</p>}
        {(result.kind==="outside"||result.kind==="meal-dizziness"||result.kind==="multi-advice") && result.alsoDriving &&
          <p className="font-semibold">现在不要开车。如果已经在路上，请在安全地点停车或换人开。</p>}
        {result.kind==="unavailable" && index===turns.length-1 && turn.requestRevision===revision.current && !draft.trim() &&
          <button type="button" disabled={busy||saving} className="min-h-11 rounded-xl border px-3"
            onClick={()=>void send(turn.question,turn.requestTopic,turn)}>
            {busy?"正在重试…":"重试这条问题"}
          </button>}
      </article>;})}
    </section>
    <form onSubmit={event=>{event.preventDefault();void send(draft,confirmed??null);}} className="space-y-2 rounded-2xl border border-[#d5e1d1] bg-white p-4">
      <label htmlFor="yang-session-question" className="font-semibold">你的问题</label>
      {confirmed && <button type="button" disabled={busy||saving} onClick={()=>{revision.current++;setConfirmed(null);visibleCitation.current=null;activeAdvice.current=null;discussion.current=null;pendingQuestion.current=null;guide.current=null;}} className="ml-3 min-h-11 underline">切换话题</button>}
      <textarea id="yang-session-question" value={draft} autoComplete="off" spellCheck={false} maxLength={320} rows={2}
        onChange={event=>setDraft(event.target.value)} placeholder="例如：午饭吃完就想睡，平时可以怎么调整？"
        className="block w-full rounded-xl border border-[#a7b9a2] p-3 text-base"/>
      <button type="submit" disabled={busy||saving||!(normalizeQuestion(draft)||(guide.current&&normalizeShortGuidedReply(draft)))} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 font-semibold text-white disabled:opacity-55">{busy?"正在回答…":"发送"}</button>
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
