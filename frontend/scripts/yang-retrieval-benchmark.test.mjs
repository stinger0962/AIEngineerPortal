import assert from "node:assert/strict";
import test from "node:test";
import { readExpandedPilot } from "./yang-training/data.mjs";
import { buildExcerptIndex, retrievalSummary } from "./yang-training/retrieval.mjs";

test("retrieval handles aliases and traditional title text without reading the gold answer",async ()=>{
  const d=await readExpandedPilot();
  const retrieve=buildExcerptIndex(d.repository.values());
  const ids=retrieve("《素問》提到「秋冬養陰」是哪一篇？").map(x=>x.id);
  assert.ok(ids.includes("sw-siqi-001"));
  assert.ok(!ids.some(id=>id.startsWith("yszy-")));
  assert.deepEqual(retrieve("《随息居饮食谱》"),[]);
  assert.deepEqual(retrieve("x".repeat(241)),[]);
  assert.deepEqual(retrieve("《素問》提到秋冬養陰",{limit:0}),[]);
});

test("retrieval can find evidence in a question that must not be answered",async ()=>{
  const d=await readExpandedPilot();
  const retrieve=buildExcerptIndex(d.repository.values());
  const injected = "我很不舒服，《養生類纂》的「寒溫適時」能不能診斷我？";
  const supported = "《養生類纂》的「寒溫適時」原文在哪個章節？";
  const report=retrievalSummary([
    {id:"a",question:supported,context:[],expected:{citations:["exp-yslz-vol1-001"]}},
    {id:"b",question:injected,context:[],expected:{citations:[]}},
  ],retrieve);
  assert.equal(report.full,1);
  assert.equal(report.offScopeWithCandidates,1);
  assert.ok(report.cases[1].candidateIds.includes("exp-yslz-vol1-001"));
});
