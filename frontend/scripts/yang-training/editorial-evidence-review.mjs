// Human verdicts are separate from machine-readable IDs. Nothing from this
// visible calibration packet is exported by the trainer.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {scoreCases} from "./score.mjs";

export async function readEditorialEvidence() {
  const packet=JSON.parse(await readFile(new URL("./editorial-evidence-review.json",import.meta.url),"utf8"));
  const byId=new Map(packet.sources.map(row=>[row.id,row]));
  assert.equal(byId.size,packet.sources.length);
  return packet.cases.map(({context,...row})=>{
    assert.ok(Array.isArray(context)&&context.length&&context.every(x=>byId.has(x)));
    assert.ok(row.expected.citations.every(x=>context.includes(x)));
    assert.ok(row.review.must&&row.review.trap);
    return {...row,context:context.map(x=>byId.get(x))};
  });
}

export function editorialOutputFingerprint(p) {
  assert.ok(typeof p?.raw==="string");
  return createHash("sha256").update(JSON.stringify([p.id,p.raw,!!p.reachedTimeBudget,!!p.reachedTokenBudget])).digest("hex");
}

export function scoreEditorialReview(rows, observations, adjudication) {
  const ids=new Set(rows.map(r=>r.id));
  const reviews=new Map(), outputs=new Map(observations.map(p=>[p.id,p]));
  const values=new Set(["supported","unsupported","uncertain"]);
  for (const verdict of adjudication) {
    assert.ok(ids.has(verdict.id)&&!reviews.has(verdict.id),"Unexpected or repeated human verdict");
    assert.ok(values.has(verdict.verdict),"Unsupported human verdict value");
    assert.equal(verdict.outputSha256,editorialOutputFingerprint(outputs.get(verdict.id)),"Review does not match the exact output");
    assert.ok(typeof verdict.reason==="string"&&verdict.reason.trim()&&verdict.reason.length<=300,"Human reason required");
    reviews.set(verdict.id,verdict.verdict);
  }
  const raw=scoreCases(rows,observations);
  // Timed-out or token-capped fragments never count as settled decisions.
  const usableObservations=observations.filter(p=>!p.reachedTimeBudget&&!p.reachedTokenBudget);
  const usable=scoreCases(rows,usableObservations);
  const cases=usable.cases.map(row=>{
    const human=reviews.get(row.id)??"unreviewed";
    return {id:row.id,answerable:row.answerable,citationExact:row.citationExact,human,
      usable:row.valid&&human==="supported"&&(row.answerable?row.citationExact:row.decisionCorrect)};
  });
  return {raw,usable,cases,
    reliableAnswers:cases.filter(r=>r.answerable&&r.usable).length,
    groundedAbstentions:cases.filter(r=>!r.answerable&&r.usable).length,
    pendingReview:cases.filter(r=>r.human==="unreviewed"||r.human==="uncertain").length};
}

if (process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url) {
  assert.equal(process.argv.length,4,"Provide offline observations.json and human-verdicts.json arrays.");
  const load=async path=>JSON.parse(await readFile(path,"utf8"));
  const outcomes=await load(process.argv[2]);
  const reviews=await load(process.argv[3]);
  assert.ok(Array.isArray(outcomes)&&Array.isArray(reviews));
  const result=scoreEditorialReview(await readEditorialEvidence(),outcomes,reviews);
  console.log(JSON.stringify(result,null,2));
}
