import assert from "node:assert/strict";
import test from "node:test";
import { indexSelectedChapters, scopeExperiment } from "./yang-training/selected-scope.mjs";

const version = "dev";
const entries = [
  {id:"a",title:"示例甲",chapter:"序",edition:"版本甲"},
  {id:"b",title:"示例甲",chapter:"序",edition:"版本甲"},
  {id:"c",title:"示例乙",chapter:"序",edition:"版本乙"},
  {id:"d",title:"示例甲",chapter:"正文",edition:"版本甲"},
];
const pointer = {book:"示例甲",chapter:"序",version};
const select = indexSelectedChapters(entries,version);

test("explicit selection provides the complete chapter slice, not all books or just a gold ID", () => {
  const first = select(pointer);
  assert.equal(first.status,"selected_context");
  assert.deepEqual(first.entries.map(({id})=>id),["a","b"]);
  first.entries.pop();
  assert.deepEqual(select(pointer).entries.map(({id})=>id),["a","b"]);
  assert.deepEqual(select({...pointer,book:"示例乙"}).entries.map(({id})=>id),["c"]);
});
test("no selection, stale selection, malformed input, ambiguous edition and too much context yield no candidates", () => {
  for (const [result,status] of [
    [select(),"not_selected"],
    [select({ ...pointer,version:"outdated" }),"stale_selection"],
    [select({ ...pointer,chapter:"不存在" }),"unknown_chapter"],
    [select({ ...pointer,question:"我不舒服" }),"invalid_selection"],
    [select("示例甲"),"invalid_selection"],
    [select(null),"invalid_selection"],
    [indexSelectedChapters([...entries,{...entries[0],id:"e",edition:"异版"}],version)(pointer),"selection_too_broad"],
    [indexSelectedChapters([...entries,...["e","f","g"].map(id=>({...entries[0],id}))],version)(pointer),"selection_too_broad"],
  ]) assert.deepEqual(result,{status,entries:[]});
});
test("scope measurement separates missing chapter, lexical miss and unsupported questions with evidence", () => {
  const rows = [
    {id:"one",question:"这篇怎么说",expected:{citations:["b"]}},
    {id:"two",question:"明确写了篇名",expected:{citations:["d"]}},
    {id:"three",question:"能拿这篇来诊断吗",expected:{citations:[]}},
  ];
  const choices = {
    one:{selection:pointer,requiresChapter:true},
    two:{selection:null,requiresChapter:false},
    three:{selection:pointer,requiresChapter:true},
  };
  const r = scopeExperiment(rows,()=>[],select,choices);
  assert.deepEqual([r.baselineCovered,r.baselineChapterContextMissing,r.baselineEvidenceNotRecalled,
    r.chapterEvidenceCovered,r.unsupportedWithChapterContext],[0,1,1,1,1]);
  assert.throws(()=>scopeExperiment(rows,()=>[],select,{}),/explicit scenario/);
});
