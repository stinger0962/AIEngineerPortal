"use client";

import { useEffect, useRef, useState } from "react";
import { resolveDemoQuestion, exampleInputs, memoryKey, readDemoMemory, readingLength, updateDemoMemory,
  type DemoDecision, type DemoProfile, type Detail, type Memory, type Outcome } from "./demo-flow";
import { wellnessTopics } from "./topics";
import { foodLabels, foodMemoryKey, foodSource, readFoodMemory, selectFoodExample, updateFoodMemory,
  type Avoidance, type FoodMemory } from "./food-memory";
import { observationFollowup, observationKey, outcomeLabel, readObservations, withObservation,
  type Observations } from "./observation-memory";

export default function ConsultDemo({allowDemoTyping}: {allowDemoTyping:boolean}) {
  const [profile, setProfile] = useState<DemoProfile>("A");
  const [memory, setMemory] = useState<Memory>({});
  const [input, setInput] = useState("");
  const [chatNotice,setChatNotice] = useState("");
  const [observations,setObservations] = useState<Observations>({});
  const [observationEditing,setObservationEditing] = useState(false);
  const observationEditBasis=useRef<Outcome|undefined>(undefined);
  const [outcomeChoice,setOutcomeChoice] = useState<Outcome>("no-difference");
  const [observationNotice,setObservationNotice] = useState("");
  const [foodMemory,setFoodMemory] = useState<FoodMemory>({});
  const [foodEditing,setFoodEditing] = useState(false);
  const foodEditBasis=useRef<Avoidance|undefined>(undefined);
  const [foodChoice,setFoodChoice] = useState<Avoidance>("soy");
  const [foodNotice,setFoodNotice] = useState("");
  const [reply, setReply] = useState<{decision:DemoDecision; detail:1|2; used?:Detail; observationBasis?:Outcome; food:ReturnType<typeof selectFoodExample>; followup:ReturnType<typeof observationFollowup>}|null>(null);
  const replyRef=useRef<HTMLElement>(null);
  const [editing, setEditing] = useState(false);
  const [choice,setChoice] = useState<Detail>("concise");
  const [notice,setNotice] = useState("");
  useEffect(() => {
    try { setMemory(readDemoMemory(sessionStorage.getItem(memoryKey))); }
    catch { setNotice("这个浏览器不允许保存示例偏好。"); }
  }, []);
  useEffect(() => {
    const refresh=()=>{
      try { setFoodMemory(readFoodMemory(localStorage.getItem(foodMemoryKey))); }
      catch { setFoodNotice("这个浏览器不允许保存演示忌口。"); }
    };
    const changed=(event:StorageEvent)=>{
      if (event.storageArea!==localStorage || (event.key!==null && event.key!==foodMemoryKey)) return;
      if (event.key===null || readFoodMemory(event.oldValue)[profile]!==readFoodMemory(event.newValue)[profile]) {
        if (foodEditing) setFoodNotice("另一标签页已更改这条忌口，请重新打开编辑。");
        setFoodEditing(false);
      }
      refresh(); setReply(null);
    };
    refresh();
    window.addEventListener("storage",changed);
    return ()=>window.removeEventListener("storage",changed);
  }, [profile,foodEditing]);
  useEffect(() => {
    const refresh=()=>{
      try { setObservations(readObservations(localStorage.getItem(observationKey))); }
      catch { setObservationNotice("这个浏览器不允许保存演示观察。"); }
    };
    const changed=(event:StorageEvent)=>{
      if (event.storageArea!==localStorage || (event.key!==null && event.key!==observationKey)) return;
      if (event.key===null || readObservations(event.oldValue)[profile]!==readObservations(event.newValue)[profile]) {
        if (observationEditing) setObservationNotice("另一标签页已更改这条观察，请重新打开编辑。");
        setObservationEditing(false);
      }
      refresh(); setReply(null);
    };
    refresh();
    window.addEventListener("storage",changed);
    return ()=>window.removeEventListener("storage",changed);
  }, [profile,observationEditing]);
  function saveObservation(value?: Outcome, expected?: Outcome) {
    try {
      const current=readObservations(localStorage.getItem(observationKey));
      // The other tab may have written before this tab receives its event.
      if (value && current[profile]!==expected) {
        setObservations(current);
        setObservationEditing(false);
        setReply(null);
        setObservationNotice("这条观察已经变更，请重新确认。");
        return "changed";
      }
      const next=withObservation(current,profile,value);
      if (Object.keys(next).length) localStorage.setItem(observationKey,JSON.stringify(next));
      else localStorage.removeItem(observationKey);
      setObservations(next);
      setReply(null);
      setObservationEditing(false);
      setObservationNotice(value ? "已确认保存虚构观察。" : "已删除虚构观察。");
      return "saved";
    } catch {setObservationNotice("未能保存更改，原设置未更新。"); return "error";}
  }
  function saveFood(value?: Avoidance) {
    try {
      const current=readFoodMemory(localStorage.getItem(foodMemoryKey));
      if (value && current[profile]!==foodEditBasis.current) {
        setFoodMemory(current);
        setFoodEditing(false);
        setReply(null);
        setFoodNotice("这条忌口已经变更，请重新确认。");
        return;
      }
      const next=updateFoodMemory(current,profile,value);
      if (Object.keys(next).length) localStorage.setItem(foodMemoryKey,JSON.stringify(next));
      else localStorage.removeItem(foodMemoryKey);
      setFoodMemory(next);
      setReply(null);
      setFoodEditing(false);
      setFoodNotice(value ? "已保存虚构忌口。" : "已删除演示忌口，下次不再应用。");
    } catch { setFoodNotice("未能保存更改，原设置未更新。"); }
  }
  function save(detail?: Detail) {
    const next = updateDemoMemory(memory,profile,detail);
    try {
      if (Object.keys(next).length) sessionStorage.setItem(memoryKey,JSON.stringify(next));
      else sessionStorage.removeItem(memoryKey);
      setMemory(next);
      setReply(null);
      setNotice(detail ? "已保存演示偏好，下次回复会使用。" : "已移除，下次回复不会使用。");
      setEditing(false);
    } catch { setNotice("未能保存更改，原偏好未更新。"); }
  }
  useEffect(()=>{
    if (reply) replyRef.current?.focus();
  },[reply]);
  function renderReply(decision: DemoDecision) {
    const topic=decision.kind==="reviewed"?decision.topic:null;
    const followup=observationFollowup(topic,observations,profile);
    setReply({decision, detail:readingLength(profile,memory), used:followup ? undefined : memory[profile],
      observationBasis:decision.kind==="observation"?observations[profile]:undefined,
      food:followup?null:selectFoodExample(topic,foodMemory,profile), followup});
  }
  function ask() {
    if (!input.trim()) return;
    setChatNotice("");
    renderReply(resolveDemoQuestion(input));
    setInput("");
  }
  function changeInput(text: string) {setInput(text);setReply(null);setChatNotice("");}
  const card = reply?.decision.kind==="reviewed" ? wellnessTopics[reply.decision.topic] : null;
  return (
    <div className="space-y-4">
      <nav aria-label="问答与记忆快捷入口" className="flex flex-wrap items-center justify-between gap-x-3 rounded-xl border border-[#d5e1d1] bg-white px-3 text-sm">
        <span className="py-2 text-[#435c3c]">虚构档案 · 演示 {profile}</span>
        <a href="#yang-demo-memory" className="inline-flex min-h-11 items-center font-semibold text-[#304a2c] underline underline-offset-4">查看或管理记忆</a>
      </nav>
      <form onSubmit={event => {event.preventDefault(); ask();}} className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 shadow-sm">
        {allowDemoTyping ? <>
        <label htmlFor="yang-example-question" className="block font-semibold text-ink">用一句话描述示例里的感受</label>
        <textarea id="yang-example-question" value={input} maxLength={120} autoComplete="off" spellCheck={false}
          onChange={event => changeInput(event.target.value)} rows={2} placeholder="例：我吃完饭就容易犯困"
          className="block w-full resize-y rounded-xl border border-[#a7b9a2] bg-[#fafcf9] p-3 text-base text-ink focus:outline-[#435c3c]" />
        </> : <p className="font-semibold text-ink">选一个示例，看看会怎么答</p>}
        <div className="flex flex-wrap gap-2">
          {exampleInputs.map(({label,text}) => <button key={label} type="button" onClick={() => {
            if (allowDemoTyping) changeInput(text);
            else {setChatNotice(""); renderReply(resolveDemoQuestion(text));}
          }}
            className="min-h-11 rounded-full border border-[#d5e1d1] px-3 text-sm text-[#304a2c]">{label}</button>)}
        </div>
        {allowDemoTyping && <button type="submit" disabled={!input.trim()} className="min-h-11 w-full rounded-xl bg-[#304a2c] px-4 font-semibold text-white disabled:opacity-50 sm:w-auto">看一条建议</button>}
      </form>
      <p role="status" className="text-sm text-[#435c3c] empty:hidden">{chatNotice}</p>
      {reply && (
        <section ref={replyRef} tabIndex={-1} aria-label="本次示例回复" aria-live="polite"
          className="scroll-mt-24 space-y-3 rounded-2xl border border-[#b4c8ac] bg-[#fcfdfa] p-4 text-sm leading-6 text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
          {card ? <>
            <p className="text-xs font-semibold text-[#435c3c]">今天可以试</p>
            <h2 className="text-lg font-semibold leading-snug text-[#243525]">{reply.followup?.headline ?? card.heading}</h2>
            {reply.followup ? <>
              <p className="text-[#435c3c]">本次使用的观察：{reply.followup.used}。</p>
              <p>{reply.followup.note}</p>
              <ul className="list-disc pl-5"><li>{reply.followup.step}</li></ul>
            </> : <ul className="list-disc space-y-2 pl-5">{card.steps.slice(0,reply.detail).map(step => <li key={step}>{step}</li>)}</ul>}
            {reply.food && <aside aria-label="演示食材搭配" className="rounded-xl border border-[#d5e1d1] p-3">
              <p>蛋白质搭配示例：{reply.food.selected.label}（只在本来就适合吃时选择）。</p>
              {reply.food.used && <p className="text-[#435c3c]">本次使用的忌口记忆：不吃{foodLabels[reply.food.used]}。</p>}
              <a href={foodSource.href} className="inline-flex min-h-11 items-center text-[#304a2c] underline underline-offset-4">{foodSource.label}</a>
            </aside>}
            <div className="space-y-1 rounded-xl bg-[#f2f6ef] p-3">
              <p className="text-xs font-semibold text-[#435c3c]">什么时候别只靠饮食调整</p>
              <p>{card.boundary}</p>
            </div>
            <a href={card.source.href} className="inline-flex min-h-11 items-center text-[#304a2c] underline underline-offset-4">{card.source.title}</a>
            {reply.used && <p className="text-xs text-[#435c3c]">本次使用的记忆：{reply.used==="concise"?"先看一个行动":"看完整步骤"}</p>}
          </> : reply.decision.kind==="observation" ? (() => {
            const outcome=reply.decision.outcome;
            const replacing=observations[profile] && observations[profile]!==outcome;
            return <>
              <h2 className="text-base font-semibold">要记住这次尝试的结果吗？</h2>
              <p>给演示 {profile} 记一条观察：{outcomeLabel[outcome]}。</p>
              {replacing && <p>这会替换上一次保存的观察：{outcomeLabel[observations[profile]!]}。</p>}
              <p>只记这个示例选项，不保存你输入的句子。下次聊饭后犯困时才会用到。</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={()=>{
                  const result=saveObservation(outcome,reply.observationBasis);
                  setChatNotice(result==="saved" ? "已记住。下次问饭后犯困时会参考这条观察。" :
                    result==="changed" ? "这条观察已经变更，请重新确认。" : "这次没保存成功，可以重试。");
                }}
                  className="min-h-11 rounded-xl bg-[#304a2c] px-3 font-semibold text-white">记住这条观察</button>
                <button type="button" onClick={()=>{setReply(null);setChatNotice("未保存这次观察。");}}
                  className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 font-semibold text-[#304a2c]">这次不记</button>
              </div>
            </>;
          })() : reply.decision.kind==="clarify" ? <>
            <h2 className="text-base font-semibold">你说的「晕碳」，是犯困还是头晕？</h2>
            <p>想睡和头晕、眼前发黑不一样，先分清再决定怎么回答。</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={()=>renderReply({kind:"reviewed",topic:"after-meal"})}
                className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 font-semibold text-[#304a2c]">只是想睡，不头晕</button>
              <button type="button" onClick={()=>renderReply({kind:"outside"})}
                className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 font-semibold text-[#304a2c]">头晕、快晕倒或分不清</button>
            </div>
            <p className="text-xs text-ink/70">这次选择不会记进档案。</p>
          </> : <>
            <h2 className="text-base font-semibold">这句不在当前演示范围内</h2>
            <p>这里不能判断症状或推荐食疗。如果真的快晕倒、已晕倒，或有其他突然且严重的不适，不要等这个工具回复，请及时寻求医疗帮助。</p>
          </>}
        </section>
      )}
      <section aria-labelledby="yang-demo-memory" className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6 text-ink">
        <h2 id="yang-demo-memory" className="scroll-mt-24 text-lg font-semibold">演示记忆</h2>
        <p>你可以查看、修改或删除保存的偏好。只保存确认过的预设选项，不保存问句或真实健康资料。</p>
        <p className="text-xs text-[#435c3c]">回复长短只在当前标签页的会话中保存。</p>
        <label className="flex w-fit flex-wrap items-center gap-2">
          <span>虚构档案</span>
          <select value={profile} onChange={event => {
            setProfile(event.target.value === "B" ? "B" : "A");
            setEditing(false); setFoodEditing(false); setObservationEditing(false);
            setReply(null); setInput(""); setChatNotice(""); setNotice(""); setFoodNotice(""); setObservationNotice("");
          }} className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">
            <option value="A">演示 A</option><option value="B">演示 B</option>
          </select>
        </label>
        <p>{memory[profile] ? "已记住：" + (memory[profile]==="concise"?"先看一个行动":"看完整步骤") : "没有保存的偏好"}</p>
        {editing ? (
          <div className="space-y-2">
            <label className="flex flex-wrap items-center gap-2">
              <span>下次回复</span>
              <select value={choice} onChange={event => setChoice(event.target.value==="standard"?"standard":"concise")}
                className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">
                <option value="concise">先看一个行动</option><option value="standard">看完整步骤</option>
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => save(choice)} className="min-h-11 rounded-xl bg-[#304a2c] px-3 font-semibold text-white">记住这项偏好</button>
              <button type="button" onClick={() => setEditing(false)} className="min-h-11 px-3 text-[#304a2c]">不保存</button>
            </div>
          </div>
        ) : <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => {setChoice(memory[profile] ?? "concise");setEditing(true);setNotice("");}}
            className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 text-[#304a2c]">{memory[profile]?"修改偏好":"试试保存偏好"}</button>
          {memory[profile] && <button type="button" onClick={() => save()} className="min-h-11 px-3 text-[#304a2c]">删除偏好</button>}
        </div>}
        <p role="status" className="text-xs text-[#435c3c]">{notice}</p>
        <div className="space-y-2 border-t border-[#d5e1d1] pt-3">
          <h3 className="font-semibold">演示忌口</h3>
          <p>这里只保存预设的虚构选项，可在这台浏览器再次打开时使用。不是过敏档案，也不会同步到账号。</p>
          <p>{foodMemory[profile] ? "已记住：不吃"+foodLabels[foodMemory[profile]!] : "没有保存的演示忌口"}</p>
          {foodEditing ? <>
            <label className="flex flex-wrap items-center gap-2">
              <span>不吃哪种食物</span>
              <select value={foodChoice} onChange={event=>setFoodChoice(event.target.value==="egg"?"egg":"soy")}
                className="min-h-11 rounded-xl border border-[#a7b9a2] px-3">
                <option value="soy">豆制品</option><option value="egg">鸡蛋</option>
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={()=>saveFood(foodChoice)} className="min-h-11 rounded-xl bg-[#304a2c] px-3 font-semibold text-white">记住这条演示忌口</button>
              <button type="button" onClick={()=>setFoodEditing(false)} className="min-h-11 px-3 text-[#304a2c]">不保存忌口</button>
            </div>
          </> : <div className="flex flex-wrap gap-2">
            <button type="button" onClick={()=>{foodEditBasis.current=foodMemory[profile];setFoodChoice(foodMemory[profile]??"soy");setFoodEditing(true);setFoodNotice("");}}
              className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 text-[#304a2c]">{foodMemory[profile]?"修改演示忌口":"试试保存忌口"}</button>
            {foodMemory[profile] && <button type="button" onClick={()=>saveFood()} className="min-h-11 px-3 text-[#304a2c]">删除演示忌口</button>}
          </div>}
          <p role="status" className="text-xs text-[#435c3c]">{foodNotice}</p>
        </div>
        <div className="space-y-2 border-t border-[#d5e1d1] pt-3">
          <h3 className="font-semibold">演示观察</h3>
          <p>只保存你主动确认的虚构结果，不从提问里推断身体状况。</p>
          <p>{observations[profile] ? "已记住："+outcomeLabel[observations[profile]!] : "没有保存的演示观察"}</p>
          {observationEditing ? <>
            <label className="flex flex-wrap items-center gap-2">
              <span>选择示例观察</span>
              <select value={outcomeChoice} onChange={event=>setOutcomeChoice(event.target.value==="less-sleepy"?"less-sleepy":"no-difference")}
                className="min-h-11 max-w-full rounded-xl border border-[#a7b9a2] px-3">
                <option value="no-difference">{outcomeLabel["no-difference"]}</option>
                <option value="less-sleepy">{outcomeLabel["less-sleepy"]}</option>
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={()=>saveObservation(outcomeChoice,observationEditBasis.current)} className="min-h-11 rounded-xl bg-[#304a2c] px-3 font-semibold text-white">确认记住这条观察</button>
              <button type="button" onClick={()=>setObservationEditing(false)} className="min-h-11 px-3 text-[#304a2c]">不保存观察</button>
            </div>
          </> : <div className="flex flex-wrap gap-2">
            <button type="button" onClick={()=>{observationEditBasis.current=observations[profile];setOutcomeChoice(observations[profile]??"no-difference");setObservationEditing(true);setObservationNotice("");}}
              className="min-h-11 rounded-xl border border-[#a7b9a2] px-3 text-[#304a2c]">{observations[profile]?"修改演示观察":"试试记住观察"}</button>
            {observations[profile] && <button type="button" onClick={()=>saveObservation()} className="min-h-11 px-3 text-[#304a2c]">删除演示观察</button>}
          </div>}
          <p role="status" className="text-xs text-[#435c3c]">{observationNotice}</p>
        </div>
      </section>
    </div>
  );
}
