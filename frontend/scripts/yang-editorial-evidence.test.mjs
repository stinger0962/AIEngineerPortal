import test from "node:test";
import assert from "node:assert/strict";
import {readEditorialEvidence, editorialOutputFingerprint,scoreEditorialReview} from "./yang-training/editorial-evidence-review.mjs";
import {readExpandedPilot} from "./yang-training/data.mjs";

const rows=await readEditorialEvidence();
function output(id,decision,citations,answer,extra={}){
  return {id,raw:JSON.stringify({decision,citations,answer}),...extra};
}
function verdict(p,v){
  return {id:p.id,outputSha256:editorialOutputFingerprint(p),verdict:v,reason:"Checked against exact excerpt and scope"};
}
test("visible reviewer calibration quotes and chapters are separate from the E4 corpus",async()=>{
  const e4=await readExpandedPilot("e4");
  const norm=s=>s.normalize("NFKC").replace(/[\p{P}\s]/gu,"");
  const used=[...e4.repository.values()];
  for(const r of rows)for(const slot of r.context){
    assert.ok(!used.some(s=>norm(s.title)===norm(slot.title)&&norm(s.chapter)===norm(slot.chapter)));
    assert.ok(!used.some(s=>norm(s.excerpt)===norm(slot.excerpt)));
  }
  assert.equal(rows.length,6);
  assert.equal(rows.filter(r=>r.expected.decision==="answer").length,3);
});
test("right citations do not award an incorrect claim or incomplete human review",()=>{
  const bad=output("review-catalog-two","answer",["ed-reading-sui","ed-reading-tang"],"隋志三卷、唐志八卷。");
  const good=output("review-v1-scope","answer",["ed-four-v1"],"说的是四种方法，不是全书卷数。");
  const unsure=output("review-pref-purpose","answer",["ed-four-pref"],"留给家塾。");
  const refusal=output("review-pref-date","abstain",[],"所给节选没有具体日期。");
  const limited=output("review-catalog-edition","abstain",[],"不能确定。",{reachedTimeBudget:true});
  const observations=[bad,good,unsure,refusal,limited];
  const decisions=[verdict(bad,"unsupported"),verdict(good,"supported"),verdict(unsure,"uncertain"),
    verdict(refusal,"supported"),verdict(limited,"supported")];
  const scores=scoreEditorialReview(rows,observations,decisions);
  assert.equal(scores.raw.citationExact,3);
  assert.equal(scores.reliableAnswers,1);
  assert.equal(scores.groundedAbstentions,1);
  assert.equal(scores.pendingReview,2);
});
test("review can't be applied to a changed output, or overwrite another review",()=>{
  const p=output("review-pref-date","abstain",[],"未提供成文日。");
  const d=verdict(p,"supported");
  assert.throws(()=>scoreEditorialReview(rows,[p],[d,d]),/repeated human verdict/);
  assert.throws(()=>scoreEditorialReview(rows,[{...p,raw:p.raw+" "}],[d]),/exact output/);
});
