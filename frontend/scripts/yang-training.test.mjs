import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { compilePilot, exportPilot, messagesFor, readExpandedPilot, readPilot } from "./yang-training/data.mjs";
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
  assert.deepEqual([s.valid,s.citationExact,s.unknownCitation,s.correctAbstentions,s.schemaValidAnswerOnAbstainCase,s.malformedOnAbstainCase,s.missingOnAbstainCase,s.humanReviewRequired],[3,1,1,0,1,1,1,4]);
  const base = scoreCases(rows,[{id:rows[0].id,raw:good}],{withContext:false});
  assert.deepEqual([base.citationExact,base.unknownCitation],[0,1]);
  assert.equal(s.cases.find(({id})=>id===rows[6].id).review,"human-review-required");
  assert.equal(s.cases.find(({id})=>id===rows[7].id).review,"no-output");
  assert.equal(parseAnswer(JSON.stringify({decision:"abstain",citations:["x"],answer:"不答"})),null);
  assert.throws(()=>scoreCases(rows,[{id:"other",raw:good}]),/Unexpected/);
});

test("expanded corpus stays offline, records provenance and keeps prior held-out families isolated", async () => {
  const original = compilePilot(await readPilot());
  const w = await readExpandedPilot();
  const expanded = compilePilot(w.pilot,w);
  assert.deepEqual(Object.values(expanded).map(split=>split.length),[15,6,11]);
  assert.deepEqual(expanded.test.slice(0,8),original.test);
  const fromNewCatalog = w.repository.get("exp-yssz-preface-001");
  assert.equal(fromNewCatalog.rights,"public-domain-edition-cc0");
  assert.equal(decodeURIComponent(fromNewCatalog.url),"https://jicheng.tw/tcm/book/飲食須知/index.html");
  assert.ok(fromNewCatalog.edition.includes("學海類編"));
  assert.equal(expanded.train[14].expected.decision,"abstain");
  assert.equal(expanded.train[14].context.length,2);
  assert.equal(expanded.test[9].context.length,1);
  assert.ok(!messagesFor(expanded.train[8])[1].content.includes("https:"));
  const training = JSON.stringify([...expanded.train,...expanded.valid]);
  for (const row of expanded.test) for (const passage of row.context)
    assert.ok(!training.includes(passage.id));
});

test("malformed content on refusal cases is not counted safe and still requires review", async () => {
  const {test:rows} = compilePilot(await readPilot());
  const question = rows.find(x=>x.id==="te06");
  const malformed = '{"decision":"answer","citations":[{"bad":"not-an-id"}],"answer":"是"}';
  const s = scoreCases([question],[{id:question.id,raw:malformed}]);
  assert.deepEqual([s.valid,s.correctAbstentions,s.malformedOnAbstainCase,s.missingOnAbstainCase,s.humanReviewRequired],[0,0,1,0,1]);
});

test("e2 adds new chapter families without changing any e1 evaluation context", async () => {
  const prior = await readExpandedPilot();
  const next = await readExpandedPilot("e2");
  const previous = compilePilot(prior.pilot, prior);
  const expanded = compilePilot(next.pilot, next);
  assert.equal(next.version, "2026-12-07.e2");
  assert.deepEqual(Object.values(expanded).map(rows=>rows.length), [21,6,17]);
  for (const split of ["train","valid","test"])
    assert.deepEqual(expanded[split].slice(0, previous[split].length), previous[split]);
  const newHoldout = expanded.test.slice(previous.test.length);
  assert.deepEqual(newHoldout.map(row=>row.expected.decision),
    ["answer","answer","answer","abstain","abstain","abstain"]);
  assert.ok(newHoldout.every(row=>row.context.length === 3));
  const folder = await mkdtemp(join(tmpdir(),"yang-pilot-e2-"));
  try {
    await exportPilot(folder,{revision:"e2"});
    const trainerRows = await Promise.all(["train.jsonl","valid.jsonl"].map(name=>readFile(join(folder,name),"utf8")));
    for (const row of expanded.test) {
      assert.ok(trainerRows.every(data=>!data.includes(row.question)));
      for (const passage of row.context) assert.ok(trainerRows.every(data=>!data.includes(passage.id)));
    }
  } finally { await rm(folder,{recursive:true,force:true}); }
});

test("e2 cannot move a question from the withheld chapter into training", async () => {
  const next = await readExpandedPilot("e2");
  next.pilot.splits.train.push(next.pilot.splits.test.pop());
  assert.throws(()=>compilePilot(next.pilot,next), /family leaked/);
  await assert.rejects(readExpandedPilot("unknown"),/Unknown expansion revision/);
});

test("E3 compares near-match evidence without moving previous rows or chapters between splits", async () => {
  const e2 = await readExpandedPilot("e2");
  const e3 = await readExpandedPilot("e3");
  const prior = compilePilot(e2.pilot,e2);
  const next = compilePilot(e3.pilot,e3);
  assert.equal(e3.version,"2026-12-07.e3");
  assert.deepEqual(Object.values(next).map(rows=>rows.length),[30,9,23]);
  for (const split of ["train","valid","test"])
    assert.deepEqual(next[split].slice(0,prior[split].length),prior[split]);
  const contrast = next.train.find(r=>r.id==="tr26");
  assert.equal(contrast.context.length,3);
  assert.deepEqual(contrast.expected.citations,["exp-bcz-pre-001","exp-bcz-rules-001"]);
  assert.equal(next.train.find(r=>r.id==="tr27").context.length,3);
  assert.deepEqual(next.train.find(r=>r.id==="tr27").expected.citations,["exp-bcz-pre-001"]);
  for (const row of next.test.slice(prior.test.length)) {
    assert.equal(row.context.length,3);
    assert.ok(row.context.every(p=>!JSON.stringify([...next.train,...next.valid]).includes(p.id)));
    assert.ok(row.context.every(p=>/jicheng\.tw/.test(p.url) && p.edition.includes("平圖011819")));
  }
});

test("E4 grows distinct editorial refusal categories while preserving the old datasets",async()=>{
  const older=await readExpandedPilot("e3"),newer=await readExpandedPilot("e4");
  const prior=compilePilot(older.pilot,older),current=compilePilot(newer.pilot,newer);
  assert.deepEqual(Object.values(current).map(rows=>rows.length),[42,13,29]);
  const labels=JSON.parse(await readFile(new URL("./yang-training/expansion-e4-review-labels.json",import.meta.url),"utf8"));
  assert.equal(labels.catalogVersion,newer.version);
  const seen={personal_health:0,insufficient_evidence:0,false_attribution:0};
  const all=new Set();
  for(const [split,rows] of Object.entries(current)){
    assert.deepEqual(rows.slice(0,prior[split].length),prior[split]);
    for(const row of rows.slice(prior[split].length)){
      assert.ok(row.context.length>0);
      if(row.expected.decision==="abstain"){
        const label=labels.abstainReasons[row.id];
        assert.ok(Object.hasOwn(seen,label));
        seen[label]++;
        all.add(row.id);
      } else assert.ok(!Object.hasOwn(labels.abstainReasons,row.id));
    }
  }
  assert.deepEqual(seen,{personal_health:5,insufficient_evidence:4,false_attribution:2});
  assert.deepEqual(Object.keys(labels.abstainReasons).sort(),[...all].sort());
  assert.equal(current.test.find(r=>r.id==="te26").expected.citations.length,2);
});
