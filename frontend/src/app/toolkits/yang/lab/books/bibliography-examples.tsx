const catalogue = "https://zh.wikisource.org/zh-hant/欽定四庫全書總目_(四庫全書本)/子部/卷116";
const catalogueLabel = "《钦定四库全书总目》四库全书本 · 子部卷116";
const dietEntry = "飮膳正要三卷〈浙江范懋柱家天一閣藏本〉";
const authorEntry = "元和斯輝撰〈和斯輝原作忽思慧今改正〉";
const foodEntry = "飮食須知八卷〈編修程晉芳家藏本〉";

const examples = [
  {
    id: "volumes",
    question: "《饮膳正要》是三卷还是八卷？",
    answer: "这份目录著录《饮膳正要》三卷。八卷是《饮食须知》的卷数。",
    excerpts: [dietEntry, foodEntry],
  },
  {
    id: "author",
    question: "和斯辉与忽思慧是两位合著者吗？",
    answer: "这条目录没有列两位合著者。它题作「和斯辉撰」，括注说明原作「忽思慧」。",
    excerpts: [authorEntry],
  },
  {
    id: "holding",
    question: "知道是天一阁藏本，就能确定索书号吗？",
    answer: "不能。这条目录记载的是浙江范懋柱家天一阁藏本，没有提供索书号。",
    excerpts: [dietEntry],
  },
] as const;

export default function BibliographyExamples() {
  return (
    <section aria-labelledby="bibliography-examples-title" className="space-y-3 rounded-2xl border border-[#d5e1d1] bg-white p-4 sm:p-6">
      <h2 id="bibliography-examples-title" className="font-semibold text-[#304a2c]">书目核对示例</h2>
      <p className="text-sm leading-6 text-ink/75">点开看结论和依据。这里是人工核对的示例，不是模型生成的答案。</p>
      {examples.map(({id,question,answer,excerpts}) => (
        <details key={id} className="rounded-xl border border-[#d5e1d1] px-3">
          <summary className="min-h-11 cursor-pointer py-3 text-sm font-semibold leading-6 text-[#304a2c]">{question}</summary>
          <div className="space-y-2 pb-3 text-sm leading-6 text-ink">
            <p>{answer}</p>
            <p className="text-xs font-semibold text-ink/75">目录原文</p>
            {excerpts.map(excerpt => (
              <blockquote key={excerpt} className="break-words border-l-2 border-[#d5e1d1] pl-3" lang="zh-Hant">「{excerpt}」</blockquote>
            ))}
            <a href={catalogue + "#:~:text=" + encodeURIComponent(excerpts[0])}
              className="inline-flex min-h-11 items-center break-words text-[#304a2c] underline underline-offset-4">
              {catalogueLabel}
            </a>
          </div>
        </details>
      ))}
    </section>
  );
}
