import assert from "node:assert/strict";
import test from "node:test";
import {auditEvidence,providerExcerptCards} from "./yang-training/evidence-audit.mjs";

const source = {id:"passage-a",title:"测试典籍",chapter:"序",edition:"甲本",
  excerpt:"测试引文",url:"https://example.invalid/safe"};
const alternate = {...source,id:"passage-b",edition:"乙本",url:"https://example.invalid/other"};
const data=[source,alternate], v="test-version";
const answer=(citations,decision="answer")=>JSON.stringify({decision,citations,answer:"unreviewed"});

test("valid structure does not mean the citation exists or supports the claim",()=>{
  assert.deepEqual(auditEvidence(answer([]),data),{structure:"valid",provenance:"missing_citations"});
  assert.equal(auditEvidence(answer(["forged"]),data).provenance,"citation_out_of_scope");
  assert.equal(auditEvidence(answer([source.id]),data).provenance,"known_citations_claim_unverified");
  assert.equal(auditEvidence(answer([],"abstain"),data).provenance,"not_applicable");
  assert.deepEqual(auditEvidence('{"decision":"abstain","citations":[],"answer":null}',data),
    {structure:"invalid",provenance:"not_checked"});
});

test("extract-only prototype uses the exact trusted edition even for identical quotes",()=>{
  const result=providerExcerptCards(data,v,{version:v,ids:[alternate.id]},{reviewedLookup:true});
  assert.deepEqual(result,{status:"catalogue_excerpts_only",cards:[alternate],generatedTextShown:false});
});

test("not approved, bad references, same-version unknown references or added prose show nothing",()=>{
  const good={version:v,ids:[source.id]};
  assert.equal(providerExcerptCards(data,v,good).status,"lookup_not_approved");
  for (const [suggestion,status] of [
    [{...good,answer:"not accepted"},"bad_selection"],
    [{...good,ids:[]},"bad_selection"],
    [{...good,ids:[source.id,source.id]},"bad_selection"],
    [{...good,version:"old"},"stale_selection"],
    [{...good,ids:[source.id,"forged"]},"citation_out_of_scope"],
  ]) {
    assert.deepEqual(providerExcerptCards(data,v,suggestion,{reviewedLookup:true}),
      {status,cards:[],generatedTextShown:false});
  }
});
