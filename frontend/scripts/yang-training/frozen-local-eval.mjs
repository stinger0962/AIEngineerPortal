import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {lstat,mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {compilePilot,messagesFor,readExpandedPilot} from "./data.mjs";

const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const stem=s=>s.normalize("NFKC").replace(/[\p{P}\p{Z}\s]/gu,"");
const chapterKey=p=>stem(p.title)+":"+stem(p.chapter.split(" · ")[0]);
const lines=rows=>rows.map(r=>JSON.stringify(r)).join("\n")+"\n";
const fields=(obj,keys)=>assert.deepEqual(Object.keys(obj??{}).sort(),[...keys].sort());

export async function auditFrozenPacket(packet, known) {
  const {version,repository,pilot}=known;
  assert.equal(packet.against,version);
  fields(packet,["against","editionSources","hypothetical","id","rows"]);
  assert.equal(packet.hypothetical,true);
  assert.match(packet.id,/^[a-z0-9-]+$/);
  assert.ok(Array.isArray(packet.editionSources)&&packet.editionSources.length>0);
  const notices=new Set(packet.editionSources);
  for (const source of notices) {
    const url=new URL(source);
    assert.equal(url.origin,"https://jicheng.tw");
    assert.match(url.pathname,/^\/tcm\/book\/[^/]+\/index\.html$/);
    assert.ok(!url.hash&&!url.search&&!url.username&&!url.password);
  }
  const allKnown = compilePilot(pilot,known);
  const priorPrompts=new Set(Object.values(allKnown).flat().map(row=>stem(row.question)));
  const priorChapters=new Set([...repository.values()].map(chapterKey));
  const priorText=new Set([...repository.values()].map(s=>stem(s.excerpt)));
  const priorIds=new Set(repository.keys()), rowIds=new Set(), prompts=new Set(), sourcesById=new Map(), chapters=new Set();
  assert.ok(Array.isArray(packet.rows)&&packet.rows.length>=2&&packet.rows.length<=40);
  for (const row of packet.rows) {
    fields(row,["id","question","context","expected"]);
    assert.match(row.id,/^f\d{2,}$/);
    assert.ok(!rowIds.has(row.id));
    rowIds.add(row.id);
    assert.ok(typeof row.question==="string"&&stem(row.question)&&row.question.length<=240);
    const question=stem(row.question);
    assert.ok(!priorPrompts.has(question),"Question overlaps a prior workflow split.");
    assert.ok(!prompts.has(question),"Duplicate frozen question.");
    prompts.add(question);
    assert.ok(Array.isArray(row.context)&&row.context.length>0&&row.context.length<=4);
    const inRow=new Set();
    for (const p of row.context) {
      fields(p,["id","title","chapter","edition","excerpt","rights","url"]);
      assert.ok([p.title,p.chapter,p.edition,p.excerpt].every(s=>typeof s==="string"&&stem(s)));
      assert.ok(p.excerpt.length<=30 && notices.has(p.url));
      assert.equal(p.rights,"public-domain-edition-cc0");
      assert.match(p.id,/^frozen-[a-z0-9-]+$/);
      assert.ok(!inRow.has(p.id));
      inRow.add(p.id);
      assert.ok(!priorIds.has(p.id)&&!priorChapters.has(chapterKey(p))&&!priorText.has(stem(p.excerpt)),
        "Source ID, chapter, or excerpt overlaps an existing workflow split.");
      chapters.add(chapterKey(p));
      if (sourcesById.has(p.id)) assert.deepEqual(p,sourcesById.get(p.id));
      else sourcesById.set(p.id,p);
    }
    fields(row.expected,["answer","citations","decision"]);
    assert.ok(typeof row.expected.answer==="string"&&stem(row.expected.answer)&&row.expected.answer.length<=450);
    const citations=row.expected.citations;
    assert.ok(Array.isArray(citations)&&new Set(citations).size===citations.length&&citations.every(id=>inRow.has(id)));
    assert.equal(row.expected.decision,citations.length?"answer":"abstain");
  }
  const inference=lines(packet.rows.map(row=>({id:row.id,messages:messagesFor(row)})));
  const evaluation=lines(packet.rows);
  const answers=packet.rows.filter(r=>r.expected.decision==="answer").length;
  return {
    inference,evaluation,
    manifest:{
      format:"yang-local-held-aside/v1",id:packet.id,
      comparedAgainst:version,cases:packet.rows.length,answer:answers,abstain:packet.rows.length-answers,
      chapters:chapters.size,inferenceSha256:digest(inference),evaluationSha256:digest(evaluation),
      notice:"Authored and frozen locally; independent of the listed training and visible workflow splits, not a scored blind trial."
    },
  };
}

const regular=async path=>{
  const info=await lstat(path);
  assert.ok(info.isFile()&&info.size<=150_000,"Use an ordinary local file of bounded size.");
  return readFile(path,"utf8");
};
const safeDir=async(path, expected)=>{
  assert.ok((await lstat(path)).isDirectory(),"Expected a real directory.");
  assert.deepEqual((await readdir(path)).sort(),expected);
};
const write=(path,bytes)=>writeFile(path,bytes,{flag:"wx",mode:0o600});

export async function freezeLocal(packetPath, directory) {
  const packet=JSON.parse(await regular(packetPath));
  const {inference,evaluation,manifest}=await auditFrozenPacket(packet,await readExpandedPilot("e3"));
  const root=resolve(directory);
  await mkdir(root,{mode:0o700});
  await mkdir(resolve(root,"inference"),{mode:0o700});
  await mkdir(resolve(root,"scoring"),{mode:0o700});
  await write(resolve(root,"inference","prompts.jsonl"),inference);
  await write(resolve(root,"scoring","reference.jsonl"),evaluation);
  await write(resolve(root,"manifest.json"),JSON.stringify(manifest,null,2)+"\n");
  return manifest;
}

export async function verifyFrozenLocal(directory, commitmentPath) {
  const root=resolve(directory);
  await safeDir(root,["inference","manifest.json","scoring"]);
  await safeDir(resolve(root,"inference"),["prompts.jsonl"]);
  await safeDir(resolve(root,"scoring"),["reference.jsonl"]);
  const [manifest,commitment,inference,evaluation]=await Promise.all([
    regular(resolve(root,"manifest.json")),regular(commitmentPath),regular(resolve(root,"inference","prompts.jsonl")),
    regular(resolve(root,"scoring","reference.jsonl")),
  ]);
  const parsed=JSON.parse(manifest);
  assert.deepEqual(parsed,JSON.parse(commitment),"Local material differs from external commitment.");
  assert.equal(digest(inference),parsed.inferenceSha256);
  assert.equal(digest(evaluation),parsed.evaluationSha256);
  return parsed;
}

if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url) {
  const [mode,a,b]=process.argv.slice(2);
  assert.ok(process.argv.length===5&&["freeze","verify"].includes(mode),"Use freeze <local packet.json> <new dir> or verify <dir> <public commitment.json>.");
  console.log(JSON.stringify(await (mode==="freeze"?freezeLocal:verifyFrozenLocal)(a,b),null,2));
}
