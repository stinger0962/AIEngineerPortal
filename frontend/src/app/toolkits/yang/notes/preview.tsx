"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import DigestiveJournalPreview from "./digestive-journal-preview";
import {
  stageDemoNote, decodeNotes, demoDates, encodeNotes, exportProfile, initialNotes,
  observations, profiles, removeNote, storageKey, type Notes, type ProfileId, type Observation,
} from "../demo-notes";

export default function DemoNotes({ template, showDigestiveJournal = false }: { template: Observation | null; showDigestiveJournal?: boolean }) {
  const [notes, setNotes] = useState<Notes>(initialNotes);
  const [profile, setProfile] = useState<ProfileId | null>(template ? null : "alpha");
  const [date, setDate] = useState<string>(demoDates[2]);
  const [observation, setObservation] = useState<string>(template ?? "meal");
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    try {
      const data = window.sessionStorage.getItem(storageKey);
      if (data) setNotes(decodeNotes(data) ?? initialNotes);
    } catch {
      setMessage("此浏览器不能保存样本；刷新后将恢复默认档案。");
    } finally {
      setReady(true);
    }
  }, []);

  function save(next: Notes, success: string) {
    setNotes(next);
    try {
      window.sessionStorage.setItem(storageKey, encodeNotes(next));
      setMessage(success);
    } catch {
      setMessage("操作只在此页面生效；刷新后不会保留。");
    }
  }

  function download() {
    if (!profile) return;
    const content = exportProfile(notes, profile);
    if (!content) return;
    const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "yang-demo-" + profile + ".json";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <Link href="/toolkits/yang" className="inline-flex min-h-11 items-center text-sm text-[#304a2c] underline underline-offset-4">← 回问养生</Link>
      <header>
        <p className="text-sm font-semibold text-[#435c3c]">虚构档案演示</p>
        <h1 className="font-display text-3xl text-ink">养生笔记</h1>
        <p className="mt-2 text-sm text-ink/75">只有预设的虚构资料。操作暂存在此标签页，不发给服务器或模型。</p>
      </header>
      <section className="space-y-4 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6" aria-label="虚构档案">
        <label htmlFor="yang-profile" className="block text-sm font-semibold">选择虚构档案</label>
        <select id="yang-profile" className="min-h-11 w-full rounded-xl border px-3" value={profile ?? ""}
          onChange={(e) => { setProfile(e.target.value === "beta" ? "beta" : e.target.value === "alpha" ? "alpha" : null); setMessage(""); }}>
          <option value="" disabled>先选择档案</option><option value="alpha">{profiles.alpha.label}</option><option value="beta">{profiles.beta.label}</option>
        </select>
        {profile ? <p className="text-sm text-ink/80">{profiles[profile].foodNote}</p> : <p className="text-sm text-ink/80">还没有保存。先选择这条样本要存到哪个档案。</p>}
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => {
          e.preventDefault();
          if (!ready || !profile) return;
          const next = stageDemoNote(notes, profile, date, observation);
          if (next === notes) setMessage("此档案已包含这条样本。");
          else save(next, "已保存到" + profiles[profile].label + "。");
        }}>
          <label className="grid gap-1 text-sm">样本日期
            <select className="min-h-11 rounded-xl border px-3" value={date} onChange={(e) => setDate(e.target.value)}>
              {demoDates.map((d) => <option key={d}>{d}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-sm">样本观察
            <select className="min-h-11 rounded-xl border px-3" value={observation} onChange={(e) => setObservation(e.target.value)}>
              {Object.entries(observations).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <button disabled={!ready || !profile} className="min-h-11 rounded-xl bg-[#304a2c] px-4 text-white disabled:opacity-50">保存样本</button>
        </form>
        <p className="text-sm text-[#304a2c]" role="status">{message}</p>
      </section>
      {showDigestiveJournal && <DigestiveJournalPreview profile={profile} />}
      {profile && <section className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6" aria-label="当前档案时间线">
        <h2 className="text-lg font-semibold">{profiles[profile].label} · 时间线</h2>
        {notes[profile].length === 0 ? <p className="text-sm">此档案还没有样本。</p> : (
          <ul className="divide-y divide-[#d5e1d1]">
            {notes[profile].map((note) => (
              <li key={note.date + note.observation} className="flex flex-wrap items-center justify-between gap-x-3 py-2 text-sm">
                <span><time dateTime={note.date}>{note.date}</time> · {observations[note.observation]}</span>
                <button type="button" disabled={!ready} className="min-h-11 px-2 text-[#304a2c] underline"
                  aria-label={"删除 " + note.date + " " + observations[note.observation]}
                  onClick={() => save(removeNote(notes, profile, note), "已删除当前档案的样本。")}>删除</button>
              </li>
            ))}
          </ul>
        )}
        <button type="button" disabled={!ready} onClick={download} className="min-h-11 rounded-xl border px-4 text-sm text-[#304a2c]">导出当前虚构档案</button>
      </section>}
    </div>
  );
}
