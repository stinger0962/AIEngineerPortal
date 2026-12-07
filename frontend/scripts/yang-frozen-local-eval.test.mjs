import assert from "node:assert/strict";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import test from "node:test";
import {readExpandedPilot} from "./yang-training/data.mjs";
import {auditFrozenPacket,freezeLocal,verifyFrozenLocal} from "./yang-training/frozen-local-eval.mjs";

const url="https://jicheng.tw/tcm/book/example/index.html";
const source={id:"frozen-fake-source",title:"模拟书",chapter:"模拟序",edition:"模拟版",excerpt:"模拟文字",rights:"public-domain-edition-cc0",url};
const sample=()=>({against:"2026-12-07.e3",editionSources:[url],hypothetical:true,id:"test",
  rows:[
    {id:"f01",question:"这是测试问题一",context:[{...source}],expected:{decision:"answer",citations:[source.id],answer:"评分占位"}},
    {id:"f02",question:"这是测试问题二",context:[{...source}],expected:{decision:"abstain",citations:[],answer:"另一个评分占位"}}
  ]});
test("inference projection contains only system and user messages, no grading labels",async()=>{
  const r=await auditFrozenPacket(sample(),await readExpandedPilot("e3"));
  const rows=r.inference.trim().split("\n").map(JSON.parse);
  assert.ok(rows.every(row=>Object.keys(row).sort().join(",")==="id,messages"&&
    row.messages.map(p=>p.role).join(",")==="system,user"));
  assert.ok(!r.inference.includes("评分占位"));
  assert.equal(r.manifest.answer,1);
  assert.equal(r.manifest.abstain,1);
  assert.equal(r.manifest.chapters,1);
});
test("prior questions, chapters and quotations cannot enter the fresh local packet",async()=>{
  const data=await readExpandedPilot("e3");
  const chapter=data.repository.get("exp-bcz-pre-001");
  for (const property of ["chapter","excerpt","question"]) {
    const packet=sample();
    if (property==="chapter") Object.assign(packet.rows[0].context[0],{title:chapter.title,chapter:chapter.chapter});
    else if (property==="excerpt") packet.rows[0].context[0].excerpt=chapter.excerpt+"。";
    else packet.rows[0].question=data.pilot.splits.test[0][2]+"。";
    await assert.rejects(auditFrozenPacket(packet,data),/overlaps/);
  }
});
test("commitment verification rejects tampered prompts, answer labels and extra files",async()=>{
  const root=await mkdtemp(join(tmpdir(),"yang-frozen-test-"));
  try {
    const author=join(root,"input.json"),dest=join(root,"frozen"),pub=join(root,"commitment.json");
    await writeFile(author,JSON.stringify(sample()));
    const man=await freezeLocal(author,dest);
    await writeFile(pub,JSON.stringify(man));
    assert.deepEqual(await verifyFrozenLocal(dest,pub),man);
    for (const file of [join(dest,"inference","prompts.jsonl"),join(dest,"scoring","reference.jsonl")]) {
      const prior=await readFile(file,"utf8");
      await writeFile(file,prior+" ");
      await assert.rejects(verifyFrozenLocal(dest,pub),/Expected values to be strictly equal/);
      await writeFile(file,prior);
    }
    await writeFile(join(dest,"inference","answers.jsonl"),"{}");
    await assert.rejects(verifyFrozenLocal(dest,pub));
  } finally {await rm(root,{recursive:true,force:true});}
});
