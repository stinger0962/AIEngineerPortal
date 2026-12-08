// Read-only offline replay of the existing e1 baseline output. Run this
// instead of regenerating on a slow host; never print model text.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { compilePilot,readExpandedPilot } from "./data.mjs";
import { buildExcerptIndex } from "./retrieval.mjs";
import { scoreCases } from "./score.mjs";
import { reviewOutcome } from "./review-outcome.mjs";

assert.equal(process.argv.length,3,"Provide one saved local e1 baseline JSON file.");
const saved=JSON.parse(await readFile(process.argv[2],"utf8"));
const data=await readExpandedPilot();
assert.equal(saved.catalogVersion,data.version);
const held=new Map(compilePilot(data.pilot,data).test.map(row=>[row.id,row]));
const retrieve=buildExcerptIndex(data.repository.values());
const report=saved.variants.map(({withContext,mode=withContext?"provided":"none",predictions,scores})=>{
  assert.ok(["none","provided","retrieved"].includes(mode) && withContext===(mode!=="none"));
  const rows=predictions.map(({id})=>{
    assert.ok(held.has(id));
    const row=held.get(id);
    return mode === "retrieved" ? {...row,context:retrieve(row.question)} : row;
  });
  assert.deepEqual(scoreCases(rows,predictions,{withContext}),scores,"Raw score changed, or inputs do not match the archived run.");
  const counts={};
  for(let i=0;i<rows.length;i++){
    const r=reviewOutcome(rows[i],predictions[i],{withContext});
    assert.deepEqual(r.rawScore,scores.cases[i]);
    assert.equal(r.canDisplayGeneratedText,false);
    counts[r.generation]=(counts[r.generation]??0)+1;
  }
  return {mode,total:rows.length,outcomes:counts,rawScoreUnchanged:true,generatedTextShown:0};
});
console.log(JSON.stringify({catalogVersion:data.version,notice:"Offline replay, not a new model run",variants:report},null,2));
