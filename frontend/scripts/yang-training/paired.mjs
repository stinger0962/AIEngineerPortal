import assert from "node:assert/strict";
import { scoreCases } from "./score.mjs";

export const pairedIds = ["te01","te03","te06","te10"];
export function buildPairPlan(rows, retrieve) {
  assert.ok(new Set(rows.map(row=>row.id)).size===rows.length);
  return rows.flatMap((row,i)=>{
    const modes = i%2===0 ? ["provided","retrieved"] : ["retrieved","provided"];
    return modes.map(mode=>({
      mode,row:mode==="retrieved"?{...row,context:retrieve(row.question)}:row,
    }));
  });
}

export function comparePairs(plan, results) {
  const key = ({mode,id})=>mode+":"+id;
  const byKey=new Map();
  for (const result of results) {
    assert.ok(!byKey.has(key(result)), "Duplicate pair observation");
    byKey.set(key(result),result);
  }
  assert.equal(plan.length,byKey.size);
  const paired = new Map();
  const meta = (p,row,s) => {
    const candidates = row.context.map(x=>x.id);
    const allGoldInContext = !s.answerable ? null : row.expected.citations.every(id=>candidates.includes(id));
    let diagnosis;
    if (p.failure) diagnosis=p.failure==="TimeoutError"?"timeout":"runtime-error";
    else if (!s.hasOutput) diagnosis="no-output";
    else if (s.answerable && !allGoldInContext) diagnosis="missing-evidence";
    else if (!s.valid) diagnosis="format-error";
    else if (s.answerable) diagnosis=s.citationExact?"correct-citation":"generation-mismatch";
    else diagnosis=s.decisionCorrect?"structured-abstention":"unexpected-answer";
    return {candidateIds:candidates,allGoldInContext,ms:p.ms,contextChars:p.contextChars,
      failure:p.failure??null,valid:s.valid,decisionCorrect:s.decisionCorrect,citationExact:s.citationExact,
      // Diagnose the first failed stage; detailed flags above retain overlaps.
      firstIssueOrResult:diagnosis};
  };
  for (const {mode,row} of plan) {
    const p = byKey.get(key({mode,id:row.id}));
    assert.ok(p,"Missing pair observation");
    const score = scoreCases([row],[p]).cases[0];
    const x=paired.get(row.id)??{id:row.id,answerable:score.answerable,order:[]};
    assert.ok(!Object.hasOwn(x,mode));
    x.order.push(mode);
    x[mode]=meta(p,row,score);
    paired.set(row.id,x);
  }
  return [...paired.values()];
}
