export type Source = {
  title: string;
  chapter: string;
  url: string;
  kind: "古籍" | "现代健康资料";
  excerpt?: string;
  locate?: string;
};

type Passage = Source & {
  id: string;
  edition: string;
  excerpt: string;
  locate: string;
  kind: "古籍";
  rights: "public-domain-edition-cc0" | "classical-heading-only";
  crossCheck?: string;
};

export const catalogVersion = "2026-12-07.4";

// IDs identify a specific excerpt. If the text or edition changes, keep the old
// ID out of new results and assign a new one; do not silently retarget citations.
export const passages = {
  diet: {
    id: "yszy-vol1-yangsheng-001", title: "饮膳正要", chapter: "卷第一 · 養生避忌",
    edition: "中醫笈成；明景泰七年內府刊本等",
    url: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食飲有節，起居有常", locate: "養生避忌",
  },
  foodIndex: {
    id: "yszy-food-index-001", title: "饮膳正要", chapter: "卷第二 · 食物利害",
    edition: "中醫笈成；明景泰七年內府刊本等",
    url: "https://jicheng.tw/tcm/book/%E9%A3%B2%E8%86%B3%E6%AD%A3%E8%A6%81/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食物利害", locate: "食物利害",
  },
  pear: {
    id: "slbc-pear-heading-001", title: "食疗本草", chapter: "梨〈寒〉",
    edition: "中醫笈成；人民衛生出版社輯校本（僅古籍條目標題）",
    url: "https://jicheng.tw/tcm/book/%E9%A3%9F%E7%99%82%E6%9C%AC%E8%8D%89/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "梨〈寒〉", locate: "梨〈寒〉",
  },
  routine: {
    id: "sw-tianzhen-001", title: "黄帝内经素问", chapter: "上古天真論篇第一",
    edition: "中醫笈成；明嘉靖間刻本",
    url: "https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "食飲有節，起居有常", locate: "上古天真論篇第一",
  },
  seasonal: {
    id: "sw-siqi-001", title: "黄帝内经素问", chapter: "四氣調神大論篇第二",
    edition: "中醫笈成；明嘉靖間刻本",
    url: "https://jicheng.tw/tcm/book/%E9%BB%83%E5%B8%9D%E5%85%A7%E7%B6%93%E7%B4%A0%E5%95%8F/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "春夏養陽，秋冬養陰", locate: "四氣調神大論篇第二",
    crossCheck: "https://ctext.org/huangdi-neijing/si-qi-diao-shen-da-lun/zhs",
  },
  suiPreface: {
    id: "sxj-preface-001", title: "随息居饮食谱", chapter: "前序",
    edition: "中醫笈成；同治二年癸亥上海刊本",
    url: "https://jicheng.tw/tcm/book/%E9%9A%A8%E6%81%AF%E5%B1%85%E9%A3%B2%E9%A3%9F%E8%AD%9C/index.html",
    kind: "古籍", rights: "public-domain-edition-cc0", excerpt: "人以食為養", locate: "人以食為養",
  },
  suiJing: {
    id: "sxj-grain-jing-001", title: "随息居饮食谱", chapter: "穀食類 · 秔米",
    edition: "中醫笈成；同治二年癸亥上海刊本",
    url: "https://jicheng.tw/tcm/book/%E9%9A%A8%E6%81%AF%E5%B1%85%E9%A3%B2%E9%A3%9F%E8%AD%9C/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "秔米（亦作粳）", locate: "秔米（亦作粳）",
  },
  suiXian: {
    id: "sxj-grain-xian-001", title: "随息居饮食谱", chapter: "穀食類 · 秈米",
    edition: "中醫笈成；同治二年癸亥上海刊本",
    url: "https://jicheng.tw/tcm/book/%E9%9A%A8%E6%81%AF%E5%B1%85%E9%A3%B2%E9%A3%9F%E8%AD%9C/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "秈米", locate: "秈米　甘平",
  },
  suiNuo: {
    id: "sxj-grain-nuo-001", title: "随息居饮食谱", chapter: "穀食類 · 糯米",
    edition: "中醫笈成；同治二年癸亥上海刊本",
    url: "https://jicheng.tw/tcm/book/%E9%9A%A8%E6%81%AF%E5%B1%85%E9%A3%B2%E9%A3%9F%E8%AD%9C/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "糯米", locate: "糯米（一名元米，亦名占米）",
  },
  jianJing: {
    id: "sjbc-grain-jing-001", title: "食鉴本草", chapter: "谷 · 粳米",
    edition: "中醫笈成；1936 年上海世界書局《珍本醫書集成》第二冊",
    url: "https://jicheng.tw/tcm/book/%E9%A3%9F%E9%91%91%E6%9C%AC%E8%8D%89/index.html",
    kind: "古籍", rights: "classical-heading-only", excerpt: "〖粳米〗", locate: "〖粳米〗",
  },
} as const satisfies Record<string, Passage>;

const simplified: Record<string, string> = {
  飲: "饮", 療: "疗", 黃: "黄", 內: "内", 經: "经", 問: "问", 養: "养", 節: "节",
  時: "时", 氣: "气", 調: "调", 論: "论", 陽: "阳", 陰: "阴", 規: "规", 錄: "录",
  麼: "么", 說: "说", 條: "条", 處: "处", 請: "请", 幫: "帮", 裡: "里", 詞: "词", 書: "书", 裏: "里", 兒: "儿", 隨: "随", 譜: "谱", 鑑: "鉴", 穀: "谷", 類: "类", 爲: "为", 為: "为", 秈: "籼", 秔: "粳",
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
  { aliases: ["随息居饮食谱", "随息居饮食谱 前序", "人以食为养"], hits: ["suiPreface"] },
  { aliases: ["谷食类", "随息居饮食谱 谷食类"], hits: ["suiJing", "suiXian", "suiNuo"] },
  { aliases: ["粳米", "粳米条目", "古籍里的粳米"], hits: ["suiJing", "jianJing"] },
  { aliases: ["随息居饮食谱 粳米"], hits: ["suiJing"] },
  { aliases: ["食鉴本草", "食鉴本草 粳米"], hits: ["jianJing"] },
  { aliases: ["籼米", "随息居饮食谱 籼米"], hits: ["suiXian"] },
  { aliases: ["糯米", "随息居饮食谱 糯米"], hits: ["suiNuo"] },
];
export const catalogEntries: readonly Passage[] = Object.values(passages);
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
    .replace(/(?:是哪部古籍里的词|出自哪部古籍|出自哪本书|的出处在哪里|的原文在哪里|原文在哪里|的原文在哪儿|原文在哪儿|的原文|原文)$/u, "");
  const keys = aliases.get(normalized) ?? aliases.get(lookup);
  return keys?.map((key) => passages[key]) ?? [];
}
