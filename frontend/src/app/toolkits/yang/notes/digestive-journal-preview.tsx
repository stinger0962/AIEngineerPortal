import type { ProfileId } from "../demo-notes";
import { digestiveJournal, journalLabels } from "../digestive-journal";

export default function DigestiveJournalPreview({profile}: {profile: ProfileId | null}) {
  const summary = digestiveJournal(profile);
  return (
    <section className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6" aria-label="一周饮食与餐后感受">
      <h2 className="font-semibold">一周饮食与餐后感受 · 虚构样本</h2>
      {!summary ? <p className="text-sm text-ink/75">先选一个虚构档案查看样本。</p> : <>
        <p className="text-sm text-ink/80">这 7 天有 {summary.loggedDays} 天有记录，其中 {summary.discomfortDays} 天记录了餐后不适。未记录的日期不当作无不适。</p>
        <ul className="divide-y divide-[#d5e1d1] text-sm">
          {summary.days.map(({date, entry}) => <li key={date} className="grid gap-1 py-2 sm:grid-cols-[8rem_1fr]">
            <time dateTime={date}>{date}</time>
            <span>{entry ? [journalLabels.afterMeal[entry.afterMeal], journalLabels.mealTiming[entry.mealTiming], journalLabels.sleep[entry.sleep]].join(" · ") : "未记录"}</span>
          </li>)}
        </ul>
      </>}
      <p className="text-sm leading-6 text-ink/75">同一天发生不等于因果。本样本只演示记录和回看，不判断「胃弱」或其他疾病，也不给出治疗建议。</p>
      <a className="text-sm text-[#304a2c] underline" href="https://www.niddk.nih.gov/health-information/digestive-diseases/indigestion-dyspepsia/diagnosis">现代资料：美国 NIDDK 如何评估消化不良</a>
    </section>
  );
}
