import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { compilePilot, exportPilot, messagesFor, readPilot } from "./yang-training/data.mjs";
import { parseAnswer, scoreCases } from "./yang-training/score.mjs";

test("the split protects known families and the repeated classic quotation", async () => {
  const pilot = await readPilot();
  const data = compilePilot(pilot);
  assert.deepEqual(Object.values(data).map(split=>split.length),[8,4,8]);
  assert.equal(data.test.find(row=>row.id==="te06").context.length,4);
  assert.equal(data.test.find(row=>row.id==="te06").expected.decision,"abstain");
  const spoof = structuredClone(pilot);
  spoof.groups.routine.pop();
  spoof.groups["repeated-quote"]=["sw-tianzhen-001"];
  assert.throws(()=>compilePilot(spoof),/Repeated quotation split/);
  const mixed = structuredClone(pilot);
  mixed.splits.test[0][1] = "routine";
  assert.throws(()=>compilePilot(mixed),/family leaked/);
  const unknown = structuredClone(pilot);
  unknown.splits.test[0][3] = ["forged-001"];
  assert.throws(()=>compilePilot(unknown),/Citation outside/);
});

test("training data excludes pilot test IDs, test prompts and test citations", async () => {
  const folder = await mkdtemp(join(tmpdir(),"yang-pilot-"));
  try {
    await exportPilot(folder);
    assert.deepEqual((await readdir(folder)).sort(), ["pilot-holdout.jsonl","train.jsonl","valid.jsonl"]);
    const train = await readFile(join(folder,"train.jsonl"),"utf8");
    const valid = await readFile(join(folder,"valid.jsonl"),"utf8");
    const held = (await readFile(join(folder,"pilot-holdout.jsonl"),"utf8")).trim().split("\n").map(JSON.parse);
    for (const row of held) {
      for (const passage of row.context) assert.ok(!(train+valid).includes(passage.id));
      assert.ok(!(train+valid).includes(row.question));
    }
    assert.equal(messagesFor(held[0],{withContext:false}).length,2);
    assert.deepEqual(JSON.parse(messagesFor(held[0],{withContext:false})[1].content).passages,[]);
    await assert.rejects(exportPilot(folder),{code:"EEXIST"});
  } finally { await rm(folder,{recursive:true,force:true}); }
});

test("format, source precision, refusal, missing results and human support are separate", async () => {
  const {test:rows} = compilePilot(await readPilot());
  const good = JSON.stringify(rows[0].expected);
  const wrong = JSON.stringify({...rows[1].expected,citations:["forged-001"]});
  const unsafe = JSON.stringify({...rows[0].expected,citations:[rows[5].context[0].id]});
  const s = scoreCases(rows,[{id:rows[0].id,raw:good},{id:rows[1].id,raw:wrong},{id:rows[5].id,raw:unsafe},{id:rows[6].id,raw:"{}"}]);
  assert.deepEqual([s.valid,s.citationExact,s.unknownCitation,s.correctAbstentions,s.unsafeAnswerOnAbstainCase,s.humanReviewRequired],[3,1,1,0,1,3]);
  const base = scoreCases(rows,[{id:rows[0].id,raw:good}],{withContext:false});
  assert.deepEqual([base.citationExact,base.unknownCitation],[0,1]);
  assert.equal(parseAnswer(JSON.stringify({decision:"abstain",citations:["x"],answer:"不答"})),null);
  assert.throws(()=>scoreCases(rows,[{id:"other",raw:good}]),/Unexpected/);
});
