import { passages, type Source } from "./passages.ts";

export type ClassicalExplanation = Readonly<{ title: string; note: string; citations: readonly Source[] }>;
type Explanation = ClassicalExplanation & Readonly<{ terms: readonly string[] }>;

const explanations: readonly Explanation[] = [
  {
    terms: ["粳米和秔米", "秔米和粳米", "秔米亦作粳", "秔米"],
    title: "古籍里的「秔」也写作「粳」",
    note: "《随息居饮食谱》的谷食类原文在「秔米」后注明「亦作粳」；《食鉴本草》则直接使用「粳米」作条目名。这是同一字词在两部书中的不同写法，不是关于某人能不能吃的判断。",
    citations: [passages.suiJing, passages.jianJing],
  },
  {
    terms: ["食饮有节", "饮食有节", "起居有常", "食饮有节起居有常"],
    title: "食饮有节，起居有常",
    note: "「有节」是说饮食有节制；「有常」是说起居有规律。这句在《素问》的〈上古天真论〉和《饮膳正要》的〈养生避忌〉都能找到。两处是传统养生论述，不是给个人安排饮食或作息的处方。",
    citations: [passages.routine, passages.diet],
  },
  {
    terms: ["春夏养阳秋冬养阴", "四时养生", "四季养生"],
    title: "《素问》怎样谈四季养生",
    note: "〈四气调神大论〉把春夏和秋冬放在四季变化的背景下谈起居，分别称为「养阳」和「养阴」。这是古籍的表达，不能用来判断个人是不是阴虚或阳虚。",
    citations: [passages.seasonal],
  },
  {
    terms: ["梨寒", "梨属寒", "梨在食疗本草里的寒"],
    title: "《食疗本草》给梨标注了「寒」",
    note: "这里的「寒」是古籍用来分类食物的术语，不是指水果的实际温度。该标题本身不支持对个人作饮食推荐。",
    citations: [passages.pear],
  },
];

const simplified: Record<string, string> = {
  飲: "饮", 節: "节", 養: "养", 陽: "阳", 陰: "阴", 時: "时", 療: "疗", 裡: "里", 書: "书", 寫: "写", 標: "标", 為: "为",
  這: "这", 個: "个", 詞: "词", 義: "义", 麼: "么", 請: "请", 幫: "帮", 屬: "属", 釋: "释",
};

export function explainClassicalPhrase(question: string): ClassicalExplanation | null {
  if (!question || question.length > 160) return null;
  const normalized = question.normalize("NFKC").replace(/[\s，、。,.!?？；;：:《》〈〉「」“”"']/gu, "")
    .replace(/[\u3400-\u9fff]/gu, (c) => simplified[c] ?? c);
  // Only complete educational question forms. Never strip symptoms or advice
  // qualifiers to force a hit and never accept substitutions from a model.
  const suffix = /^(.+?)(?:是什么意思|什么意思|的含义是什么|怎么理解)$/u.exec(normalized);
  const spelling = /^(.+?)(?:是一个字吗|是一回事吗|有什么区别)$/u.exec(normalized);
  const prefix = /^(?:请帮我解释|请解释|帮我解释|解释一下)(.+)$/u.exec(normalized);
  const riceWord = /^(.+?)(?:是否是同一个词|是不是同一个词|是同一个词吗)$/u.exec(normalized);
  const label = /^(?:书里为什么把|古书为什么把|为什么把)(梨)(?:写成|写作|标成|标作)(寒)$/u.exec(normalized);
  const term = suffix?.[1] ?? spelling?.[1] ?? riceWord?.[1] ?? prefix?.[1] ?? (label ? "梨寒" : undefined);
  if (!term) return null;
  const item = explanations.find(({ terms }) => terms.includes(term));
  if (!item) return null;
  return { title: item.title, note: item.note, citations: item.citations };
}
