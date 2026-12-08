import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import {verifyTrainingBundle,writeTrainingBundle} from "./yang-training/training-bundle.mjs";

async function withFolder(run) {
  const root=await mkdtemp(join(tmpdir(),"yang-bundle-"));
  try { await run(root); }
  finally { await rm(root,{recursive:true,force:true}); }
}
test("E2 bytes and fingerprints reproduce exactly, with workflow holdout outside trainer inputs",()=>withFolder(async root=>{
  const a=join(root,"a"),b=join(root,"b");
  const summary=await writeTrainingBundle(a);
  assert.deepEqual(await writeTrainingBundle(b),summary);
  assert.deepEqual(await verifyTrainingBundle(a),summary);
  assert.deepEqual(await readdir(join(a,"trainer")),["train.jsonl","valid.jsonl"]);
  assert.deepEqual(await readdir(join(a,"workflow-eval")),["visible-holdout.jsonl"]);
  assert.equal(summary.catalogVersion,"2026-12-07.e2");
  assert.deepEqual(Object.values(summary.splits).map(x=>x.rows),[21,6,17]);
  for (const [split,s] of Object.entries(summary.splits)) {
    assert.match(s.sha256,/^[a-f0-9]{64}$/);
    assert.equal(s.rows,s.answerWithOneCitation+s.answerWithMultipleCitations+s.abstainWithContext+s.abstainWithoutContext);
    assert.equal(await readFile(join(a,s.name),"utf8"),await readFile(join(b,s.name),"utf8"),split);
  }
  await assert.rejects(writeTrainingBundle(a),{code:"EEXIST"});
}));
test("verifier fails closed on source revision mismatch, tampered bytes and unexpected trainer inputs",()=>withFolder(async root=>{
  const a=join(root,"a");
  await writeTrainingBundle(a);
  await assert.rejects(verifyTrainingBundle(a,"e1"),/unexpected size/);
  const train=join(a,"trainer","train.jsonl");
  const good=await readFile(train);
  await writeFile(train,Buffer.concat([Buffer.from("X"),good.subarray(1)]));
  await assert.rejects(verifyTrainingBundle(a),/fingerprint mismatch/);
  await writeFile(train,good);
  const accidental=join(a,"trainer","test.jsonl");
  await writeFile(accidental,"{}\n");
  await assert.rejects(verifyTrainingBundle(a),/Unexpected file/);
  await rm(accidental);
  await verifyTrainingBundle(a);
}));
test("verifier requires a real file, not a whole training directory or file linked into the bundle",()=>withFolder(async root=>{
  const a=join(root,"a");
  await writeTrainingBundle(a);
  const train=join(a,"trainer","train.jsonl"),linked=join(root,"copy.jsonl");
  await writeFile(linked,await readFile(train));
  await rm(train);
  await symlink(linked,train);
  await assert.rejects(verifyTrainingBundle(a),/unexpected size/);
  await rm(train);
  await mkdir(train);
  await assert.rejects(verifyTrainingBundle(a),/unexpected size/);
}));
test("E5 isolates new chapters, preserves earlier bundles, and never exports reviewer calibration",()=>withFolder(async root=>{
  const {compilePilot,readExpandedPilot} = await import("./yang-training/data.mjs");
  const {readEditorialEvidence}=await import("./yang-training/editorial-evidence-review.mjs");
  const chapter = ({title,chapter}) => [title,chapter.split(" · ")[0]].join(":");
  const audit = new Set((await readEditorialEvidence()).flatMap(row=>row.context.map(chapter)));
  const old=await readExpandedPilot("e4"), current=await readExpandedPilot("e5");
  const a=compilePilot(old.pilot,old), b=compilePilot(current.pilot,current);
  const summary=await writeTrainingBundle(join(root,"e5"),"e5");
  assert.deepEqual(await verifyTrainingBundle(join(root,"e5"),"e5"),summary);
  assert.deepEqual(Object.values(summary.splits).map(s=>s.rows),[49,17,34]);
  const chapters=new Set();
  for (const split of ["train","valid","test"]) {
    assert.deepEqual(b[split].slice(0,a[split].length),a[split]);
    const fresh=b[split].slice(a[split].length);
    const sources=new Set(fresh.flatMap(x=>x.context.map(chapter)));
    assert.equal(sources.size,1);
    assert.ok([...sources].every(x=>!chapters.has(x)&&!audit.has(x)));
    for(const source of sources) chapters.add(source);
    assert.ok(fresh.some(r=>r.expected.citations.length===1&&r.context.length>1));
    assert.ok(fresh.some(r=>r.expected.citations.length===2&&r.context.length>2));
    assert.ok(fresh.some(r=>r.expected.decision==="abstain"&&r.context.length>1));
  }
  const train=await readFile(join(root,"e5","trainer","train.jsonl"),"utf8");
  assert.doesNotMatch(train,/exp-hsxz-y-|exp-ylfq-x-/);
}));
