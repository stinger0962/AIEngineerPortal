"use client";

import { useEffect, useState } from "react";
import { demoTopic, exampleInputs, memoryKey, readDemoMemory, readingLength, updateDemoMemory,
  type DemoProfile, type Detail, type Memory, type Topic } from "./demo-flow";
import { wellnessTopics } from "./topics";

export default function ConsultDemo() {
  const [profile, setProfile] = useState<DemoProfile>("A");
  const [memory, setMemory] = useState<Memory>({});
  const [input, setInput] = useState("");
  const [reply, setReply] = useState<{topic:Topic|null; detail:1|2; used?:Detail}|null>(null);
  const [editing, setEditing] = useState(false);
  const [choice,setChoice] = useState<Detail>("concise");
  const [notice,setNotice] = useState("");
  useEffect(() => {
    try { setMemory(readDemoMemory(sessionStorage.getItem(memoryKey))); }
    catch { setNotice("这个浏览器不允许保存示例偏好。"); }
  }, []);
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
  function ask() {
    if (!input.trim()) return;
    setReply({topic:demoTopic(input), detail:readingLength(profile,memory), used:memory[profile]});
    setInput("");
  }
  const card = reply?.topic ? wellnessTopics[reply.topic] : null;
  return (
    <div className="space-y-4">
      <form onSubmit={event => {event.preventDefault(); ask();}} className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4">
        <label htmlFor="yang-example-question" className="block font-semibold text-ink">用一句话描述示例里的感受</label>
        <textarea id="yang-example-question" value={input} maxLength={120} autoComplete="off" spellCheck={false}
          onChange={event => setInput(event.target.value)} rows={2} placeholder="例：我吃完饭就容易犯困"
          className="block w-full rounded-xl border border-[#a7b9a2] p-3 text-base text-ink" />
        <div className="flex flex-wrap gap-2">
          {exampleInputs.map(({label,text}) => <button key={label} type="button" onClick={() => setInput(text)}
            className="min-h-11 rounded-full border border-[#d5e1d1] px-3 text-sm text-[#304a2c]">{label}</button>)}
        </div>
        <button type="submit" disabled={!input.trim()} className="min-h-11 rounded-xl bg-[#304a2c] px-4 font-semibold text-white disabled:opacity-50">看一条建议</button>
      </form>
      {reply && (
        <section aria-label="本次示例回复" aria-live="polite" className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6 text-ink">
          {card ? <>
            <h2 className="text-base font-semibold">{card.heading}</h2>
            <ul className="list-disc space-y-2 pl-5">{card.steps.slice(0,reply.detail).map(step => <li key={step}>{step}</li>)}</ul>
            <p className="rounded-xl bg-[#f2f6ef] p-3">{card.boundary}</p>
            <a href={card.source.href} className="inline-flex min-h-11 items-center text-[#304a2c] underline underline-offset-4">{card.source.title}</a>
            {reply.used && <p className="text-xs text-[#435c3c]">本次使用的记忆：{reply.used==="concise"?"先看一个行动":"看完整步骤"}</p>}
          </> : <>
            <h2 className="text-base font-semibold">这句不在当前演示范围内</h2>
            <p>这里不能判断症状或推荐食疗。如果真的快晕倒、已晕倒，或有其他突然且严重的不适，不要等这个工具回复，请及时寻求医疗帮助。</p>
          </>}
        </section>
      )}
      <section aria-labelledby="yang-demo-memory" className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 text-sm leading-6 text-ink">
        <h2 id="yang-demo-memory" className="text-base font-semibold">演示记忆</h2>
        <p>只在这个标签页的会话里记回复长短，不保存你的问句或身体状况。</p>
        <label className="flex w-fit flex-wrap items-center gap-2">
          <span>虚构档案</span>
          <select value={profile} onChange={event => {
            setProfile(event.target.value === "B" ? "B" : "A");
            setEditing(false); setReply(null); setInput(""); setNotice("");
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
      </section>
    </div>
  );
}
