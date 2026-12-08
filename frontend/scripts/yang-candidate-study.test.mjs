import assert from "node:assert/strict";
import test from "node:test";
import {compareCandidatePools,planCandidates} from "./yang-training/candidate-study.mjs";
import {compilePilot,readExpandedPilot} from "./yang-training/data.mjs";

const fixture=async()=>{
  const d=await readExpandedPilot("e5");
  const rows=compilePilot(d.pilot,d).test;
  return {rows,plan:planCandidates(rows,d.repository.values())};
};
test("E5 candidate pool contains no answer labels and freezes the known lexical ceiling",async()=>{
  const {rows,plan}=await fixture();
  assert.equal(plan.length,34);
  for(const x of plan){
    assert.deepEqual(Object.keys(x).sort(),["allReviewed","fixedLexicalTop4","id","query"]);
    assert.equal(x.allReviewed.length,51);
    assert.ok(x.fixedLexicalTop4.every(p=>x.allReviewed.some(o=>o.id===p.id)));
  }
  const report=compareCandidatePools(rows,plan);
  assert.equal(report.fixedLexicalTop4.candidateCoverage.full,10);
  assert.equal(report.allReviewed.candidateCoverage.full,17);
  assert.equal(report.allReviewed.candidateCoverage.noAnswerWithCandidates,17);
  assert.ok(!("rankedTop4" in report.allReviewed));
});

test("a ranker cannot inject new excerpts to hide a poor candidate stage",async()=>{
  const {rows,plan}=await fixture();
  const order=plan.map(x=>({id:x.id,fixedLexicalTop4:x.fixedLexicalTop4.map(p=>p.id).reverse(),allReviewed:x.allReviewed.map(p=>p.id)}));
  const re=compareCandidatePools(rows,plan,order);
  assert.equal(re.fixedLexicalTop4.rankedTop4.full,re.fixedLexicalTop4.candidateCoverage.full);
  order[0].allReviewed[0]="unaudited";
  assert.throws(()=>compareCandidatePools(rows,plan,order),/without adding or dropping/);
});

test("explicit zero hits means no citation candidates, not arbitrary entries",async()=>{
  const {rows,plan}=await fixture();
  const order=plan.map(x=>({id:x.id,fixedLexicalTop4:x.fixedLexicalTop4.map(p=>p.id),allReviewed:x.allReviewed.map(p=>p.id),allReviewedMatches:0}));
  const report=compareCandidatePools(rows,plan,order);
  assert.equal(report.allReviewed.rankedTop4.noAnswerWithCandidates,0);
  assert.equal(report.allReviewed.rankedTop4.full,0);
  assert.equal(report.allReviewed.candidateCoverage.full,17);
  order[0].allReviewedMatches=52;
  assert.throws(()=>compareCandidatePools(rows,plan,order),/Matched prefix/);
});
