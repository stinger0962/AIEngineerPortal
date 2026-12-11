import type { Metadata } from "next";
import Link from "next/link";

import { ProgressTracker } from "./progress-tracker";

const title = "博士毕业协商行动指南";
const description = "从核对培养要求、与导师协商到申请校内协调：一份可按实际期限使用的博士毕业行动指南。";

export const metadata: Metadata = {
  title,
  description,
  alternates: { canonical: "https://portal.leipan.cc/learn/phd-graduation" },
  openGraph: { title, description, url: "https://portal.leipan.cc/learn/phd-graduation", locale: "zh_CN", type: "article" },
};

const stages = [
  {
    id: "prepare",
    title: "先准备：确认规则、时间和卡点",
    action: "从学院或研究生院官网找本人入学年级、专业和培养类型适用的文件及过渡条款。把预答辩、送审、答辩、学位申请、最长学习年限和入职日期放进一张倒排表。每个节点标注材料、经办人和签字要求。",
    condition: "归档正式文件、本人有权保存的邮件、修改反馈和回执。只记可核实的事实；不擅自复制受限的科研数据、第三方材料或未公开成果。",
  },
  {
    id: "talk",
    title: "第一次谈：谈目标批次，不谈动机",
    action: "把目标从“老师能不能让我毕业”改成“这一批要完成哪些事项、何时复核”。先听清老师担心的是学位论文质量，还是额外发表要求。",
    script: "老师，我希望以［目标毕业批次］为目标。能不能一起列一下离送审还差哪些内容、完成标准是什么、哪天可以复核？我想按节点倒排修改。",
    condition: "答复给出了可执行的修改清单和日期，就按约推进，不必升级。只有“以后再说”时，约一次具体的复核时间。",
  },
  {
    id: "collaborate",
    title: "谈合作：把长期投稿与毕业安排分开",
    action: "如果额外投稿属于研究合作而非正式要求，可提出交接清单、明确的修改范围和截止日。毕业后是否合作由学生自愿决定，署名按实际贡献，不以签字换署名，也不做无限期承诺。",
    script: "我愿意在［日期］前完成［具体交接事项］。如果这项投稿不是本批次的必备条件，能否先按学校流程推进送审，把投稿单独安排？",
  },
  {
    id: "confirm",
    title: "书面确认：问清新增要求的适用依据",
    action: "谈完发简短纪要，列共同确认的事项、下一次检查和仍有分歧的条目。请对方更正，保留原件；对方没回复不等于同意。",
    script: "谢谢老师今天的意见。我理解目前应先完成［修改内容］，［日期］复核。关于［新增要求］，能否请您指一下适用文件及条款？如果是学位论文质量问题，也请指出需要达到的具体标准。",
    condition: "如果几次沟通仍没有明确依据、卡在签字，或者再等就会错过截止日，尽快问经办部门，不必逐级等完。",
  },
  {
    id: "coordinate",
    title: "找第三方：先做程序咨询，再请求协调",
    action: "从学院研究生教务、研究生院培养或学位部门入手，问清哪个环节必须由导师签字、不同意签字时递交到哪里、是否有导师组协调或独立学术评价路径。需要学术意见时，先核对保密与利益冲突要求；临近毕业不要把换导师当成必然捷径。",
    script: "您好，我想确认适用的毕业和学位申请流程。如果学生与导师对送审条件存在分歧，应向哪个部门提交材料？如果临近截止，是否可以先递交并取得回执？",
  },
  {
    id: "apply",
    title: "校内正式申请：把诉求写成学校能处理的事项",
    action: "递交《博士研究生毕业条件认定及学位申请流程协调申请》。正文列事实时间线、条款依据、已达与未达条件、已经尝试的沟通、最近截止日及附件目录。请求收件回执、处理时限和书面答复。",
    script: "请求明确本人适用的培养与学位授予标准、目前尚未满足的具体条件及认定依据；如符合申请条件，请明确提交材料的路径；如有学术分歧，请告知可用的协调或评价程序。",
  },
  {
    id: "external",
    title: "校外咨询：按争议类型选渠道",
    action: "可提前请熟悉教育行政或学位争议的律师看文件、时间线和就业合同。校内协调无效时，再核对有管辖权的教育主管部门和具体渠道；请律师看材料，不等于现在发律师函。若另有证据支持的师德问题，应和毕业申请分开处理，不拿投诉换签字，不公开传播未经核实的指控。",
  },
  {
    id: "review",
    title: "收到正式决定后：按原因评估复核与救济",
    action: "拿到正式文件后记下送达时间，区分是学术评价结论，还是不受理申请、不授予学位等处理。带上决定、收件回执和适用规章，尽快确认受理机关、期限和程序。不要把导师口头不同意当作校方已经作出不受理决定。",
    condition: "复核或诉讼不能保证赶上目标批次，也不替代论文质量判断。继续同步推进可做的学术准备和就业备选。",
  },
];

const plans = [
  { letter: "A", title: "按目标批次推进", body: "抓住最早的硬截止，优先完成能进入评审的工作，争取书面确认送审与答辩节点。" },
  { letter: "B", title: "接受有上限的延期", body: "核实下一批截止与剩余条件，和用人单位确认能否延后入职或先交证明。没有书面安排，不把可能性当承诺。" },
  { letter: "C", title: "保留可执行的退路", body: "评估继续就读、依法依规调整学业安排、另申项目或就业选择；先核对学籍、成本和签约后果，不用退出表态施压。" },
];

const sources = [
  { name: "《中华人民共和国学位法》", url: "https://www.moe.gov.cn/jyb_sjzl/sjzl_zcfg/zcfg_jyfl/202404/t20240426_1127804.html", detail: "第22–23条涉及公布标准与提交申请；第25–28条涉及评阅、答辩与授予；第39–41条涉及告知、申辩和复核。学术评价异议与不受理等处理适用不同的复核条款；两类复核的30日均自受理起算，不是从和导师谈话起算。" },
  { name: "教育部《研究生导师指导行为准则》", url: "https://www.moe.gov.cn/srcsite/A22/s7065/202011/t20201111_499442.html", detail: "第四项要求正确履行指导职责，禁止违规随意拖延研究生毕业；同时应区分正常的论文质量把关与不当增设条件。" },
  { name: "教育部令第41号《普通高等学校学生管理规定》", url: "https://www.moe.gov.cn/jyb_xxgk/xxgk/zhengce/guizhang/202112/t20211206_585064.html", detail: "第65条规定符合情形时向学校所在地省级教育行政部门投诉。投诉不替代学位复核，也不当然延长申请期限。" },
];

const sectionClass = "scroll-mt-20 space-y-4";
const markerClass = "text-xs font-semibold tracking-widest text-pine";

export default function PhdGraduationGuidePage() {
  return (
    <article lang="zh-CN" className="mx-auto max-w-5xl space-y-10 text-ink sm:space-y-12">
      <header className="overflow-hidden rounded-[28px] bg-gradient-to-br from-ink via-ink to-pine p-6 text-cream sm:p-10">
        <Link href="/grow" className="inline-flex min-h-11 items-center text-sm font-medium text-cream/80 underline-offset-4 hover:text-white hover:underline">← 返回「学」</Link>
        <p className="mt-4 text-sm font-semibold tracking-widest text-mint">学 · 研究生实用指南</p>
        <h1 className="mt-3 font-display text-3xl font-semibold leading-tight sm:text-5xl">{title}</h1>
        <p className="mt-5 max-w-2xl text-base leading-8 text-cream/90">导师提出更高的发表要求，或毕业时间迟迟定不下来时，先把争议变成三个可回答的问题：我适用哪套标准？现在卡在哪一步？谁能在截止日前给出答复？</p>
        <nav aria-label="阅读目录" className="mt-6 flex flex-wrap gap-2">
          {[["today", "先做三件事"], ["progress", "执行进度"], ["stages", "分级行动与话术"], ["options", "A／B／C 方案"], ["sources", "官方依据"]].map(([id, label]) => (
            <a key={id} href={`#${id}`} className="inline-flex min-h-11 items-center rounded-full border border-white/25 px-4 text-sm font-medium hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-mint">{label}</a>
          ))}
        </nav>
      </header>

      <section id="today" className={sectionClass}>
        <h2 className="font-display text-2xl font-semibold">今天先做三件事</h2>
        <ol className="grid gap-3 sm:grid-cols-3">
          {[
            ["找适用文件", "核对入学年级、学科和培养类型。期刊分级与录用口径也要看文件，别拿其他年级的标准套用。"],
            ["圈出最早截止", "找预答辩、送审和学位申请的实际截止日。毕业证、学位证与入职材料可能有不同时间表。"],
            ["写一页进度表", "分别写已满足的条款、论文待修改事项、需要谁决定和最迟何时答复。先拿这页去沟通。"],
          ].map(([heading, body], index) => (
            <li key={heading} className="rounded-2xl border border-pine/20 bg-mint/30 p-4 sm:p-5">
              <p className={markerClass}>0{index + 1}</p>
              <h3 className="mt-1 text-lg font-semibold">{heading}</h3>
              <p className="mt-2 text-sm leading-7 text-ink/80">{body}</p>
            </li>
          ))}
        </ol>
        <p className="rounded-xl border border-ember/25 bg-ember/5 px-4 py-3 text-sm leading-7"><strong>如果截止迫近：</strong> 同一天联系经办部门，确认是否能先提交、如何取得回执。不要等导师口头承诺，也不要把达到发表指标等同于已经满足学位论文和答辩要求。</p>
      </section>

      <ProgressTracker stages={stages.map(({ id, title }) => ({ id, title }))} />

      <section id="stages" className={sectionClass}>
        <h2 className="font-display text-2xl font-semibold">从协商到正式处理</h2>
        <p className="max-w-3xl leading-7 text-ink/75">有明确进展就不必升级；遇到书面拒绝、程序卡点或硬截止，看对应步骤。括号里的内容换成自己的日期与事项。</p>
        <ol className="space-y-4">
          {stages.map(({ id, title: heading, action, script, condition }, index) => (
            <li id={`stage-${id}`} key={id} className="scroll-mt-20 grid grid-cols-[2.25rem_minmax(0,1fr)] items-start gap-3 rounded-2xl border border-ink/10 bg-white/60 p-4 sm:gap-4 sm:p-6">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-mint font-semibold text-pine" aria-label={`第 ${index} 级`}>{index}</span>
              <div className="min-w-0 space-y-3">
                <h3 className="text-lg font-semibold leading-7">{heading}</h3>
                <p className="leading-7 text-ink/85">{action}</p>
                {script && <blockquote className="rounded-r-xl border-l-2 border-pine bg-mint/30 px-3 py-3 text-sm leading-7 sm:px-4">{script}</blockquote>}
                {condition && <p className="text-sm leading-7 text-ink/75">{condition}</p>}
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section id="options" className={sectionClass}>
        <h2 className="font-display text-2xl font-semibold">三套方案同时准备</h2>
        <p className="leading-7 text-ink/75">协商、论文修改和就业风险可以并行。先读合同里的入职材料、延期和违约条款，再决定何时与用人单位沟通；不必转述师生争议。</p>
        <ul className="grid gap-3 sm:grid-cols-3">
          {plans.map(({ letter, title: heading, body }) => (
            <li key={letter} className="rounded-2xl border border-ink/10 bg-white/60 p-5">
              <p className={markerClass}>方案 {letter}</p>
              <h3 className="mt-2 text-lg font-semibold">{heading}</h3>
              <p className="mt-2 text-sm leading-7 text-ink/80">{body}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="sources" className={sectionClass}>
        <h2 className="font-display text-2xl font-semibold">官方依据</h2>
        <ul className="divide-y divide-ink/10 rounded-2xl border border-ink/10 bg-white/60">
          {sources.map(({ name, url, detail }) => (
            <li key={name} className="p-4 sm:p-5">
              <a href={url} className="font-semibold text-pine underline underline-offset-4 hover:text-ink">{name}</a>
              <p className="mt-2 text-sm leading-7 text-ink/80">{detail}</p>
            </li>
          ))}
        </ul>
        <p className="text-sm leading-7 text-ink/70">适用于中国大陆高校场景的通用参考，不是个案法律意见。提交材料前，请核对本校最新文件、受理渠道和实际期限。</p>
      </section>
    </article>
  );
}
