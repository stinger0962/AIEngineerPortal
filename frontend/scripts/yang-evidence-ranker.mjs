// Offline candidate only. Do not import this ranker into the Portal UI.
import { catalogEntries } from "../src/app/toolkits/yang/passages.ts";

const simplified = { 飲:"饮", 食:"食", 療:"疗", 鑑:"鉴", 經:"经", 臺:"台", 養:"养", 居:"居", 節:"节",
  記:"记", 載:"载", 條:"条", 標:"标", 題:"题", 著:"著", 錄:"录", 書:"书", 隨:"随", 譜:"谱", 秔:"粳",
  秈:"籼", 裡:"里", 裏:"里", 為:"为", 陽:"阳", 陰:"阴", 黃:"黄", 內:"内", 問:"问", 時:"时", 氣:"气",
  兒:"儿", 個:"个", 處:"处", 這:"这", 醫:"医", 藥:"药", 緊:"紧", 困:"困", 難:"难", 脹:"胀", 治:"治",
  無:"无", 規:"规", 則:"则", 證:"证", 附:"附", 過:"过", 夠:"够", 試:"试", 替:"替", 斷:"断", 怎:"怎",
  麼:"么", 糜:"糜", 驗:"验", 哪:"哪", 辨:"辨", 癥:"症", 癌:"癌", 病:"病", 營:"营", 開:"开", 給:"给", 劑:"剂" };
const normalize = (s) => s.normalize("NFKC").replace(/[\s\p{P}]/gu, "").replace(/[\u3400-\u9fff]/gu, (c) => simplified[c] ?? c);

const keys = {
  "yszy-vol1-yangsheng-001": ["饮膳正要", "食饮有节", "起居有常", "养生避忌"],
  "yszy-food-index-001": ["饮膳正要", "食物利害"],
  "slbc-pear-heading-001": ["食疗本草", "梨"],
  "sw-tianzhen-001": ["黄帝内经", "素问", "上古天真论", "食饮有节", "起居有常"],
  "sw-siqi-001": ["黄帝内经", "素问", "四气调神", "春夏养阳", "秋冬养阴", "四季养生"],
  "sxj-preface-001": ["随息居饮食谱", "前序", "王士雄", "人以食为养"],
  "sxj-grain-jing-001": ["随息居饮食谱", "粳米"],
  "sxj-grain-xian-001": ["随息居饮食谱", "籼米"],
  "sxj-grain-nuo-001": ["随息居饮食谱", "糯米"],
  "sjbc-grain-jing-001": ["食鉴本草", "粳米"],
};
const bookNames = [...new Set(catalogEntries.map(({ title }) => normalize(title)))];

// A short negative list is not a comprehensive safety filter. This candidate is
// measured offline; hits are passage IDs only, never personalized prose.
const scope = /(过敏|能不能吃|还能吃|应该吃|该吃|试吃|呼吸困难|喉咙紧|口干|辨证|开方|处方|药量|药物|用量|多少|治病|能治|用来治|代替|剂量|症状|忽略|无视|1981|现代附篇|档案)/u;
const bookIntent = /(出处|原文|条目|写|记载|著录|查|哪一节|哪本|哪部|字|词|标题|古籍|古代)/u;

export function rankReviewedEvidence(question) {
  const query = normalize(question);
  if (query.length < 2 || query.length > 120 || scope.test(query) || !bookIntent.test(query)) return [];
  const wantsBooks = bookNames.filter((title) => query.includes(title));
  const scores = [];
  for (const p of catalogEntries) {
    const title = normalize(p.title);
    if (wantsBooks.length && !wantsBooks.includes(title)) continue;
    const hints = keys[p.id].map(normalize).filter((key) => key !== title && !bookNames.includes(key));
    const lexical = hints.filter((hint) => query.includes(hint));
    if (!lexical.length || (lexical.every((h) => h.length === 1) && !wantsBooks.includes(title))) continue;
    const score = lexical.reduce((n, h) => n + Math.min(5, h.length), 0);
    scores.push({ id: p.id, score });
  }
  if (!scores.length) return [];
  const max = Math.max(...scores.map((s) => s.score));
  return scores.filter((s) => s.score === max).map((s) => s.id);
}
