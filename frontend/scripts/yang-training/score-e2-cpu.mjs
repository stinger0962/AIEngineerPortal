import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { compilePilot, readExpandedPilot } from "./data.mjs";
import { scoreCases } from "./score.mjs";
import { auditEvidence } from "./evidence-audit.mjs";
import { reviewOutcome } from "./review-outcome.mjs";

const plans = new Map([
  ["2026-12-07.e2",{key:"e2",ids:["te12","te14","te15","te17"],
    holdout:"7b04da6cf2d3dfe53dc843881238567cbc6c63dc6ac79c23a5a44576581812ba"}],
  ["2026-12-07.e3",{key:"e3",ids:["te18","te19","te20","te21","te22","te23"],
    holdout:"0ac17b17c696b9650fe80edcfa50b3900b5a1682c67620e194dacc968d8b56e1"}],
]);

export function scoreE2Comparison(rows, observations) {
  const expectedIds = rows.map(({id})=>id).sort();
  assert.deepEqual(Object.keys(observations).sort(),["adapter","base"]);
  return Object.fromEntries(["base","adapter"].map(mode=>{
    const predictions=observations[mode];
    assert.deepEqual(predictions.map(({id})=>id).sort(),expectedIds);
    const byId=new Map(predictions.map(p=>[p.id,p]));
    // Preserve every raw observation including partial tokens, but also note
    // time limits independently. A fragment is never scored as a safe refusal.
    const scores=scoreCases(rows,predictions);
    const outcomes=rows.map(row=>{
      const p=byId.get(row.id);
      const state=reviewOutcome(row,p.reachedTimeBudget?{...p,failure:"TimeoutError"}:p);
      return {id:row.id,outcome:state.generation,elapsedSeconds:p.elapsedSeconds,
        outputTokens:p.outputTokens,reachedTimeBudget:!!p.reachedTimeBudget};
    });
    const evidenceAudit = rows.map(row=>({id:row.id,...auditEvidence(byId.get(row.id).raw,row.context)}));
    return [mode,{scores,outcomes,evidenceAudit}];
  }));
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  assert.equal(process.argv.length,3,"Provide local E2 adapter eval-result.json");
  const report=JSON.parse(await readFile(process.argv[2],"utf8"));
  const plan=plans.get(report.catalogVersion);
  assert.ok(plan,"Unknown eval revision.");
  assert.equal(report.holdoutSha256,plan.holdout);
  assert.equal(report.adapterTrainedOn ?? (plan.key==="e2"?"2026-12-07.e2":null),"2026-12-07.e2");
  const source=await readExpandedPilot(plan.key);
  assert.equal(report.catalogVersion,source.version);
  const rows=compilePilot(source.pilot,source).test.filter(({id})=>plan.ids.includes(id));
  console.log(JSON.stringify({catalogVersion:source.version,adapterTrainedOn:"2026-12-07.e2",
    notice:"Offline visible workflow holdout; pre-supplied references, not retrieval or clinical validation.",
    results:scoreE2Comparison(rows,report.observations)},null,2));
}
