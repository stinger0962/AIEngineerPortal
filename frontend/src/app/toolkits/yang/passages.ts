export type Source = {
  title: string;
  chapter: string;
  url: string;
  kind: "古籍" | "现代健康资料";
  excerpt?: string;
};

type Passage = Source & {
  id: string;
  edition: string;
  excerpt: string;
  kind: "古籍";
  rights: "public-domain-edition-cc0" | "classical-heading-only";
  crossCheck?: string;
};

export const catalogVersion = "2026-12-07.2";

// IDs identify a specific excerpt. If the text or edition changes, keep the old
// ID out of new results and assign a new one; do not silently retarget citations.
export const passages = {
  diet: {
    id: "yszy-vol1-yangsheng-001", title: "饮膳正要", chapter: "卷第一 · 養生避忌",
    edition: "中醫笈成；明景泰七年內府刊本等",
    url: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食飲有節，起居有常",
  },
  foodIndex: {
    id: "yszy-food-index-001", title: "饮膳正要", chapter: "卷第二 · 食物利害",
    edition: "中醫笈成；明景泰七年內府刊本等",
    url: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食物利害",
  },
  pear: {
    id: "slbc-pear-heading-001", title: "食疗本草", chapter: "梨〈寒〉",
    edition: "中醫笈成；人民衛生出版社輯校本（僅古籍條目標題）",
    url: "https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "梨〈寒〉",
  },
  routine: {
    id: "sw-tianzhen-001", title: "黄帝内经素问", chapter: "上古天真論篇第一",
    edition: "中醫笈成；明嘉靖間刻本",
    url: "https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食飲有節，起居有常",
  },
  seasonal: {
    id: "sw-siqi-001", title: "黄帝内经素问", chapter: "四氣調神大論篇第二",
    edition: "中醫笈成；明嘉靖間刻本",
    url: "https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "春夏養陽，秋冬養陰",
    crossCheck: "https://ctext.org/huangdi-neijing/si-qi-diao-shen-da-lun/zhs",
  },
} as const satisfies Record<string, Passage>;

const simplified: Record<string, string> = {
  飲: "饮", 療: "疗", 黃: "黄", 內: "内", 經: "经", 問: "问", 養: "养", 節: "节",
  時: "时", 氣: "气", 調: "调", 論: "论", 陽: "阳", 陰: "阴", 規: "规", 錄: "录",
  麼: "么", 說: "说", 條: "条", 請: "请", 幫: "帮", 裡: "里",
};

const normalize = (q: string) => q.normalize("NFKC")
  .replace(/[\s，、。,.!?？；;：:《》〈〉「」]/gu, "")
  .replace(/[\u3400-\u9fff]/gu, (c) => simplified[c] ?? c);

type Key = keyof typeof passages;
const intents: { aliases: string[]; hits: Key[] }[] = [
  { aliases: ["饮膳正要", "养生避忌", "饮食有节", "食饮有节", "起居有常", "饮食作息", "作息规律"], hits: ["diet"] },
  { aliases: ["食物利害", "饮膳正要 食物利害"], hits: ["foodIndex"] },
  { aliases: ["上古天真论", "上古天真论篇第一", "素问 食饮有节", "素问 起居有常"], hits: ["routine"] },
  { aliases: ["食疗本草", "梨", "梨寒", "食疗本草 梨", "食疗本草 梨条目", "梨条目"], hits: ["pear"] },
  { aliases: ["黄帝内经", "黄帝内经素问", "素问", "四气调神大论", "四气调神大论篇第二", "四时养生", "四季养生", "春夏养阳秋冬养阴"], hits: ["seasonal"] },
  { aliases: ["古籍怎样看待日常饮食和作息", "古籍怎么说四季和作息"], hits: ["diet", "seasonal"] },
];
const aliases = new Map<string, Key[]>(intents.flatMap(({ aliases, hits }) =>
  aliases.map((alias) => [normalize(alias), hits] as const),
));

export function retrievePassages(question: string): readonly Passage[] {
  if (question.length > 160) return [];
  // Only a complete recognized library query matches. Do not extract known words
  // from a symptom, allergy, treatment request, or mixed free-form question.
  const normalized = normalize(question);
  const lookup = normalized
    .replace(/^(?:请帮我查找|请帮我查|我想查找|我想查|请查找|请查|帮我查找|帮我查|查找|查一下)/u, "")
    .replace(/(?:的原文在哪里|原文在哪里|的原文|原文)$/u, "");
  const keys = aliases.get(normalized) ?? aliases.get(lookup);
  return keys?.map((key) => passages[key]) ?? [];
}
