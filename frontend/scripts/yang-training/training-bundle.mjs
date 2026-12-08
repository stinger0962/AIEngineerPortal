import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { lstat, mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { compilePilot, messagesFor, readExpandedPilot } from "./data.mjs";

const names = {train:"trainer/train.jsonl",valid:"trainer/valid.jsonl",test:"workflow-eval/visible-holdout.jsonl"};
const jsonl = rows => rows.map(row=>JSON.stringify(row)).join("\n")+"\n";
const sha256 = data => createHash("sha256").update(data).digest("hex");
const normalized = value => value.normalize("NFKC").replace(/[\p{P}\p{Z}\s]/gu,"");

async function bundleFor(revision) {
  const data = await readExpandedPilot(revision);
  const splits = compilePilot(data.pilot,data);
  const files = new Map(), summaries = {};
  const contextsBySplit = new Map();
  for (const [split, rows] of Object.entries(splits)) {
    const ids = new Set(rows.flatMap(row=>row.context.map(p=>p.id)));
    const excerpts = new Set(rows.flatMap(row=>row.context.map(p=>normalized(p.excerpt))));
    for (const prior of contextsBySplit.values()) {
      assert.ok([...ids].every(id=>!prior.ids.has(id)), "Source ID overlaps across splits.");
      assert.ok([...excerpts].every(text=>!prior.excerpts.has(text)), "Normalized excerpt overlaps across splits.");
    }
    contextsBySplit.set(split,{ids,excerpts});
    const name = names[split];
    const bytes = Buffer.from(jsonl(split==="test" ? rows : rows.map(row=>({messages:messagesFor(row,{withTarget:true})}))),"utf8");
    files.set(name,bytes);
    const count = test => rows.filter(test).length;
    summaries[split] = {
      name, sha256:sha256(bytes), bytes:bytes.length, rows:rows.length,
      sourceIds:ids.size, questionFamilies:new Set(rows.map(row=>row.group)).size,
      answerWithOneCitation:count(row=>row.expected.citations.length===1),
      answerWithMultipleCitations:count(row=>row.expected.citations.length>1),
      abstainWithContext:count(row=>row.expected.decision==="abstain"&&row.context.length>0),
      abstainWithoutContext:count(row=>row.expected.decision==="abstain"&&row.context.length===0),
    };
  }
  const manifest = {
    format:"yang-offline-training-bundle/v1", catalogVersion:data.version, revision,
    notice:"Editorial/synthetic pilot, visible workflow holdout; not a blinded or clinical evaluation.",
    trainerInputDirectory:"trainer",
    splits:summaries,
  };
  return {files,manifest};
}

export async function writeTrainingBundle(directory, revision="e2") {
  const {files,manifest}=await bundleFor(revision);
  const root=resolve(directory);
  await mkdir(root,{mode:0o700}); // intentionally require a fresh root
  await mkdir(resolve(root,"trainer"),{mode:0o700});
  await mkdir(resolve(root,"workflow-eval"),{mode:0o700});
  for (const [file,bytes] of files)
    await writeFile(resolve(root,file),bytes,{flag:"wx",mode:0o600});
  await writeFile(resolve(root,"manifest.json"),JSON.stringify(manifest,null,2)+"\n",{flag:"wx",mode:0o600});
  return manifest;
}

async function exactDirectory(path, wanted) {
  assert.ok((await lstat(path)).isDirectory(),"Expected a real directory.");
  assert.deepEqual((await readdir(path)).sort(),[...wanted].sort(),"Unexpected file in training bundle.");
}

export async function verifyTrainingBundle(directory, revision="e2") {
  const {files,manifest}=await bundleFor(revision);
  const root=resolve(directory);
  await exactDirectory(root,["manifest.json","trainer","workflow-eval"]);
  await exactDirectory(resolve(root,"trainer"),["train.jsonl","valid.jsonl"]);
  await exactDirectory(resolve(root,"workflow-eval"),["visible-holdout.jsonl"]);
  for (const [name,expected] of files) {
    const path=resolve(root,name), entry=await lstat(path);
    assert.ok(entry.isFile() && entry.size===expected.length,"Missing file or unexpected size: "+name);
    assert.equal(sha256(await readFile(path)),sha256(expected),"Dataset fingerprint mismatch: "+name);
  }
  const path=resolve(root,"manifest.json"), expected=JSON.stringify(manifest,null,2)+"\n";
  const entry=await lstat(path);
  assert.ok(entry.isFile() && entry.size===Buffer.byteLength(expected),"Invalid manifest size or file type.");
  assert.equal(await readFile(path,"utf8"),expected,"Manifest does not match reviewed source revision.");
  return manifest;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href===import.meta.url) {
  const [action,out,revision]=process.argv.slice(2);
  assert.ok(out && ["export","verify"].includes(action) && process.argv.length<=5,"Use export|verify <directory> [e1|e2|e3|e4|e5].");
  const manifest = await (action==="export" ? writeTrainingBundle : verifyTrainingBundle)(out,revision);
  console.log(JSON.stringify(manifest,null,2)); // no prompts or health data in the manifest
}
