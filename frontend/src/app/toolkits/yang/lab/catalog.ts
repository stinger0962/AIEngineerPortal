import type { ChapterSource } from "../chapter-lookup";

export const readingLabCatalogVersion = "reading-lab.2026-12-08.2";

// Verified independently in the library catalogue. Not derived from the excerpt.
const shanjuHolding = {
  institution: "国家图书馆（台北）",
  shelfmark: "308 07365",
  url: "https://rbook.ncl.edu.tw/NCLSearch/Search/SearchDetail?SourceID=0&item=8e0a51b7b2774972b666af7187b57e37fDczNjEw0.z9taHPlCS9YSB3vtz_7zRUsxA0qXUPYQnSEGAYGbbw8_",
} as const;
const shanjuEdition = "中医笈成；元至正二十年（1360）徐仁文寫刊本";
const shanjuText = "https://jicheng.tw/tcm/book/%E5%B1%B1%E5%B1%85%E5%9B%9B%E8%A6%81/index.html";

// Development-only editorial allowlist. The training and public catalogues
// have separate versions. These are selected historical notes, not regimens.
export const readingLabAdditions = [
  {id: "lab-shanju-preface-001", title: "山居四要", chapter: "序", edition: shanjuEdition, kind: "古籍",
    excerpt: "人事儀則、興居防範、勞佚節宣之度也", locate: "人事儀則、興居防範、勞佚節宣之度也", url: shanjuText, holding: shanjuHolding},
  {id: "lab-shanju-preface-002", title: "山居四要", chapter: "序", edition: shanjuEdition, kind: "古籍",
    excerpt: "具飲食宜制，精慎去取之法，以節嗜欲也", locate: "具飲食宜制，精慎去取之法，以節嗜欲也", url: shanjuText, holding: shanjuHolding},
  {"id": "lab-exp-yssz-preface-001", "title": "饮食须知", "chapter": "序", "edition": "中医笈成；《學海類編》本", "kind": "古籍", "excerpt": "俾尊生者日用飲食中便於檢點耳", "locate": "俾尊生者日用飲食中便於檢點耳", "url": "https://jicheng.tw/tcm/book/%E9%A3%B2%E9%A3%9F%E9%A0%88%E7%9F%A5/index.html"},
  {"id": "lab-exp-yssz-preface-002", "title": "饮食须知", "chapter": "序", "edition": "中医笈成；《學海類編》本", "kind": "古籍", "excerpt": "歷觀諸家本草疏注", "locate": "歷觀諸家本草疏注", "url": "https://jicheng.tw/tcm/book/%E9%A3%B2%E9%A3%9F%E9%A0%88%E7%9F%A5/index.html"},
  {"id": "lab-exp-yslz-preface-001", "title": "养生类纂", "chapter": "序", "edition": "中医笈成；明成化甲午（1474）錢塘知縣謝熲刊本", "kind": "古籍", "excerpt": "周君既輯《養生月覽》，乃復有是書", "locate": "周君既輯《養生月覽》，乃復有是書", "url": "https://jicheng.tw/tcm/book/%E9%A4%8A%E7%94%9F%E9%A1%9E%E7%BA%82/index.html"},
  {"id": "lab-exp-bsxj-preface-001", "title": "保生心鉴", "chapter": "序", "edition": "中医笈成；《新刻保生心鑑》，清經鉏堂藍格鈔本（平圖011819）", "kind": "古籍", "excerpt": "計總三十二圖", "locate": "計總三十二圖", "url": "https://jicheng.tw/tcm/book/%E4%BF%9D%E7%94%9F%E5%BF%83%E9%91%91/index.html"},
  {"id": "lab-exp-bsxj-preface-002", "title": "保生心鉴", "chapter": "序", "edition": "中医笈成；《新刻保生心鑑》，清經鉏堂藍格鈔本（平圖011819）", "kind": "古籍", "excerpt": "命善圖者繕形摹寫", "locate": "命善圖者繕形摹寫", "url": "https://jicheng.tw/tcm/book/%E4%BF%9D%E7%94%9F%E5%BF%83%E9%91%91/index.html"},
  {"id": "lab-exp-bsxj-preface-003", "title": "保生心鉴", "chapter": "序", "edition": "中医笈成；《新刻保生心鑑》，清經鉏堂藍格鈔本（平圖011819）", "kind": "古籍", "excerpt": "正德丙寅春王正月古南沙鐵峰居士序", "locate": "正德丙寅春王正月古南沙鐵峰居士序", "url": "https://jicheng.tw/tcm/book/%E4%BF%9D%E7%94%9F%E5%BF%83%E9%91%91/index.html"},
  {"id": "lab-exp-bcz-pre-001", "title": "本草择要纲目", "chapter": "序一", "edition": "中医笈成；《珍本醫書集成》第二冊，1936 年上海世界書局刊行", "kind": "古籍", "excerpt": "今擇要僅三百五十餘種", "locate": "今擇要僅三百五十餘種", "url": "https://jicheng.tw/tcm/book/%E6%9C%AC%E8%8D%89%E6%93%87%E8%A6%81%E7%B6%B1%E7%9B%AE/index.html"},
  {"id": "lab-exp-bcz-rules-001", "title": "本草择要纲目", "chapter": "凡例", "edition": "中医笈成；《珍本醫書集成》第二冊，1936 年上海世界書局刊行", "kind": "古籍", "excerpt": "此擇必用要藥凡三百五十六種", "locate": "此擇必用要藥凡三百五十六種", "url": "https://jicheng.tw/tcm/book/%E6%9C%AC%E8%8D%89%E6%93%87%E8%A6%81%E7%B6%B1%E7%9B%AE/index.html"},
] as const satisfies readonly ChapterSource[];

// Explicitly reviewed preset, not a search-result inference. Array values from
// repeated query parameters and unknown/free-text requests never match.
export function labComparisonPreset(value: unknown) {
  if (value !== "shanju") return undefined;
  return {first: "lab-shanju-preface-001", second: "lab-shanju-preface-002"};
}
