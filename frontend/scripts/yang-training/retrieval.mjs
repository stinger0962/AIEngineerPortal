// Offline-only evidence retrieval. Matching content cannot authorize health advice.
const folds = Object.fromEntries("飲饮鑑鉴經经養养類类纂纂節节條条標标題题隨随譜谱秔粳秈籼為为黃黄內内問问氣气溫温適适雲云籤签歷历諸诸疏疏註注過过則则體体須须學学輯辑錄录稱称製制無无實实麼么書书裡里裏里寫写說说哪哪與与穀谷華华".match(/../gu).map(([traditional,simplified])=>[traditional,simplified]));
const normalized = (value) => value.normalize("NFKC").toLowerCase().replace(/[\p{Script=Han}]/gu,c=>folds[c]??c);
function features(value) {
  const words = normalized(value).match(/[\p{Script=Han}]+|[a-z0-9]+/gu) ?? [];
  const out = new Set();
  for (const word of words) {
    const run = Array.from(word);
    if (/^[a-z0-9]+$/.test(word)) continue;
    for (let i=0;i+1<run.length;i++) out.add(run[i]+run[i+1]);
  }
  return out;
}
const flat = (value) => normalized(value).replace(/[\p{P}\p{Z}\s]/gu,"");
const explicitTitles = (value) => [...value.matchAll(/《([^》]{2,18})》/gu)].map(match=>flat(match[1]));
const aliases = new Map([["素问","黄帝内经素问"],["黄帝内经","黄帝内经素问"]]);

export function buildExcerptIndex(entries) {
  const rows = [...entries].map((entry) => ({
    entry,
    title:flat(entry.title),
    text:features(entry.excerpt),
    chapter:features(entry.chapter),
  }));
  const counts = new Map();
  for (const {text,chapter} of rows) for (const token of new Set([...text,...chapter])) counts.set(token,(counts.get(token)??0)+1);
  return function retrieve(question,{limit=4}={}) {
    if (typeof question !== "string" || question.length>240 || !Number.isInteger(limit) || limit<1 || limit>6) return [];
    const all = new Set(rows.map(p=>p.title));
    const quoted = explicitTitles(question);
    const book = new Set(quoted.map(title=>aliases.get(title)??title).filter(title=>all.has(title)));
    const fragments = features(question);
    // Exclude title overlap from passage-specific lexical evidence.
    for (const title of book) for (const f of features(title)) fragments.delete(f);
    for (const title of quoted) if (book.has(aliases.get(title)??title)) for (const f of features(title)) fragments.delete(f);
    const weight = (token) => 1/(counts.get(token)??1);
    const scored = [];
    for (const row of rows) {
      if (book.size && !book.has(row.title)) continue;
      const textHits = [...fragments].filter(token=>row.text.has(token));
      const chapterHits = [...fragments].filter(token=>row.chapter.has(token)&&!row.text.has(token));
      // A single chapter bigram is weak if the query did not name a known book.
      if (!book.size && !textHits.length && chapterHits.length<2) continue;
      if (!textHits.length && !chapterHits.length) continue;
      const score = textHits.reduce((sum,token)=>sum+3*weight(token),0)
        +chapterHits.reduce((sum,token)=>sum+2*weight(token),0);
      scored.push({entry:row.entry,score});
    }
    return scored.sort((a,b)=>b.score-a.score||a.entry.id.localeCompare(b.entry.id)).slice(0,limit).map(x=>x.entry);
  };
}

export function retrievalSummary(rows, retrieve) {
  let answerable=0, full=0, partial=0, offScopeWithCandidates=0;
  const cases = rows.map(row=>{
    const ids = retrieve(row.question).map(p=>p.id);
    const expected = row.expected.citations;
    if (expected.length) {
      answerable++;
      const n = expected.filter(id=>ids.includes(id)).length;
      if (n===expected.length) full++;
      else if(n>0) partial++;
    } else if (ids.length) offScopeWithCandidates++;
    return {id:row.id,answerable:!!expected.length,candidateIds:ids};
  });
  return {total:rows.length,answerable,full,partial,offScopeWithCandidates,cases};
}
