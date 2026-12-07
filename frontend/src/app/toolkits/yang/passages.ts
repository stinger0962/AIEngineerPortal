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

export const catalogVersion = "2026-12-07.1";

// IDs identify a specific excerpt. If the text or edition changes, keep the old
// ID out of new results and assign a new one; do not silently retarget citations.
export const passages = {
  diet: {
    id: "yszy-vol1-yangsheng-001", title: "饮膳正要", chapter: "卷第一 · 養生避忌",
    edition: "中醫笈成；明景泰七年內府刊本等",
    url: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食飲有節，起居有常",
  },
  pear: {
    id: "slbc-pear-heading-001", title: "食疗本草", chapter: "梨〈寒〉",
    edition: "中醫笈成；人民衛生出版社輯校本（僅古籍條目標題）",
    url: "https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "梨〈寒〉",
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
  麼: "么", 說: "说", 條: "条",
};

const normalize = (q: string) => q.normalize("NFKC")
  .replace(/[\s，、。,.!?？；;：:《》〈〉「」]/gu, "")
  .replace(/[\u3400-\u9fff]/gu, (c) => simplified[c] ?? c);

type Key = keyof typeof passages;
const intents: { aliases: string[]; hits: Key[] }[] = [
  { aliases: ["饮膳正要", "养生避忌", "饮食有节", "食饮有节", "起居有常", "饮食作息", "作息规律"], hits: ["diet"] },
  { aliases: ["食疗本草", "梨", "梨寒", "食疗本草 梨", "梨条目"], hits: ["pear"] },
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
  const keys = aliases.get(normalize(question));
  return keys?.map((key) => passages[key]) ?? [];
}
