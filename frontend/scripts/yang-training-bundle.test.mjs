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
