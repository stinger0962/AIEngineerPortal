type Labelled = Readonly<{title:string; chapter:string}>;

// Only fold characters found in the curated book and chapter labels. This is
// not semantic search, diagnosis, or a general Chinese translation utility.
const folds = new Map([
  ["飲","饮"],["療","疗"],["鑑","鉴"],["鑒","鉴"],["黃","黄"],["內","内"],
  ["經","经"],["問","问"],["隨","随"],["譜","谱"],["須","须"],["養","养"],["類","类"],
  ["擇","择"],["綱","纲"],["氣","气"],["調","调"],["論","论"],["穀","谷"],["秔","粳"],
  ["秈","籼"],["節","节"],["體","体"],["圖","图"],
]);
const normalized=(text:string)=>Array.from(text.normalize("NFKC").replace(/[\p{P}\p{Z}\s]/gu,""),
  c=>folds.get(c)??c).join("");

export function filterCatalogueLabels<T extends Labelled>(entries:readonly T[], query:unknown):readonly T[] {
  if (typeof query!=="string"||query.length>40) return [];
  if (!query.trim()) return entries;
  const key=normalized(query);
  if (!key) return [];
  return entries.filter(({title,chapter})=>
    (normalized(title)+normalized(chapter)).includes(key));
}

// Literal contiguous quotation lookup, restricted to one explicitly selected book.
// Never combine snippets or interpret search input.
export function filterCatalogueQuote<T extends Labelled & Readonly<{excerpt:string}>>(
  entries:readonly T[], book:string, query:unknown,
):readonly T[] {
  if (!book || typeof query !== "string" || query.length > 40) return [];
  const eligible = entries.filter(({title}) => title === book);
  if (!query.trim()) return eligible;
  const key = query.normalize("NFKC").trim()
    .replace(/^[「『“"]/u,"").replace(/[」』”"]$/u,"").trim();
  if (Array.from(key).length < 2 || !/[\p{L}\p{N}]/u.test(key)) return [];
  return eligible.filter(({excerpt}) => excerpt.normalize("NFKC").includes(key));
}
