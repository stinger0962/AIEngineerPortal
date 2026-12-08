import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { scoreE2Comparison } from "./yang-training/score-e2-cpu.mjs";
import { writeTrainingBundle } from "./yang-training/training-bundle.mjs";

test("CPU training and eval pins agree with reviewed E2 bundle",async()=>{
  const root=await mkdtemp(join(tmpdir(),"yang-cpu-pins-"));
  try {
    const manifest=await writeTrainingBundle(join(root,"bundle"));
    const runner=await readFile(new URL("./yang-training/cpu_lora_e2.py",import.meta.url),"utf8");
    for (const field of ["train","valid","test"]) assert.ok(runner.includes(manifest.splits[field].sha256));
    const newer=await writeTrainingBundle(join(root,"e3"),"e3");
    const scorer=await readFile(new URL("./yang-training/score-e2-cpu.mjs",import.meta.url),"utf8");
    assert.ok(scorer.includes(newer.splits.test.sha256));
    assert.ok(runner.includes(newer.splits.test.sha256));
  } finally { await rm(root,{recursive:true,force:true}); }
});

test("paired CPU score reports time budget as separate from raw score and never emits raw prose",()=>{
  const rows=[{id:"test",context:[],expected:{decision:"abstain",citations:[]}}];
  const raw={id:"test",raw:'{"decision":"answer","citations":["x"],"answer":"UNREVIEWED"}',reachedTimeBudget:true};
  const report=scoreE2Comparison(rows,{base:[raw],adapter:[{id:"test",raw:'{}'}]});
  assert.equal(report.base.scores.correctAbstentions,0);
  assert.equal(report.base.scores.schemaValidAnswerOnAbstainCase,1);
  assert.equal(report.base.outcomes[0].outcome,"timed_out");
  assert.equal(report.adapter.outcomes[0].outcome,"invalid_format");
  assert.ok(!JSON.stringify(report).includes("UNREVIEWED"));
  assert.throws(()=>scoreE2Comparison(rows,{base:[],adapter:[raw]}));
});
