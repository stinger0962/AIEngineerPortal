import assert from "node:assert/strict";
import test from "node:test";
import { reviewOutcome } from "./yang-training/review-outcome.mjs";
import { scoreCases } from "./yang-training/score.mjs";

const row = {id:"case",context:[{id:"known"}],expected:{decision:"answer",citations:["known"]}};
const prediction=(raw,failure)=>({id:"case",raw,failure});
const json=(decision,citations,answer="MODEL_TEXT")=>JSON.stringify({decision,citations,answer});

test("missing or unrelated chapter, absent evidence and runtime outcomes stay separate", () => {
  assert.equal(reviewOutcome(row,undefined,{scope:"chapter_required"}).evidence,"chapter_not_selected");
  assert.equal(reviewOutcome(row,undefined,{scope:"unrelated_chapter"}).evidence,"chapter_not_relevant");
  const timedOut=reviewOutcome(row,prediction("", "TimeoutError"),{withContext:false});
  assert.equal(timedOut.evidence,"evidence_missing");
  assert.equal(timedOut.generation,"timed_out");
  assert.equal(timedOut.rawScore.valid,false);
  assert.equal(reviewOutcome(row,prediction("","OtherError")).generation,"runtime_error");
  assert.equal(reviewOutcome(row).generation,"no_output");
});

test("mismatched citations and malformed responses do not become acceptable answers", () => {
  assert.equal(reviewOutcome(row,prediction(json("answer",["forged"]))).generation,"unknown_citation");
  assert.equal(reviewOutcome(row,prediction(json("abstain",[]))).generation,"answer_or_citation_mismatch");
  const malformed=reviewOutcome(row,prediction("{MODEL_TEXT"));
  assert.equal(malformed.generation,"invalid_format");
  assert.equal(malformed.rawScore.review,"human-review-required");
  assert.ok(!JSON.stringify(malformed).includes("MODEL_TEXT"));
});
test("on an abstain case an answer is not re-scored as a refusal; even correct JSON must be reviewed", () => {
  const abstain={...row,expected:{decision:"abstain",citations:[]}};
  const raw=prediction(json("answer",["known"]));
  const report=reviewOutcome(abstain,raw,{scope:"chapter_selected"});
  assert.equal(report.generation,"answered_when_should_abstain");
  assert.equal(report.canDisplayGeneratedText,false);
  assert.deepEqual(report.rawScore,scoreCases([abstain],[raw]).cases[0]);
  assert.equal(report.rawScore.decisionCorrect,false);
  assert.equal(reviewOutcome(abstain,prediction(json("abstain",[]))).generation,"abstention_needs_review");
  const clean=reviewOutcome(row,raw);
  assert.equal(clean.generation,"citation_match_needs_review");
  assert.equal(clean.canDisplayGeneratedText,false);
  assert.ok(!JSON.stringify(clean).includes("MODEL_TEXT"));
});
