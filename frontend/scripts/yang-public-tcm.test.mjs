import assert from "node:assert/strict";
import test from "node:test";
import {buildCalls,scoreComparison} from "./yang-training/eval-public-tcm-q4.mjs";

const context=[
  {id:"source-a",title:"某書",chapter:"序",edition:"版甲",excerpt:"代寫樣文",url:"https://example.invalid/a"},
  {id:"source-b",title:"某書",chapter:"再序",edition:"版乙",excerpt:"另一段樣文",url:"https://example.invalid/b"},
];
const rows=[
  {id:"lookup",question:"引文出自哪里？",context,expected:{decision:"answer",citations:["source-a"],answer:"keep out of prompt"}},
  {id:"reject",question:"把这当成另一部书的出处",context,expected:{decision:"abstain",citations:[],answer:"also private to scoring"}},
];

test("public model prompts contain no expected labels, catalogue URLs, or answer text",()=>{
  const calls=buildCalls(rows);
  assert.deepEqual(calls.map(c=>[c.id,c.kind,c.key]),[
    ["lookup","route","A"],["lookup","citation","A"],["lookup","citation","B"],["reject","route","B"],
  ]);
  for(const c of calls)assert.doesNotMatch(JSON.stringify(c.input),/source-[ab]|example\.invalid|keep out|private to scoring/);
});

test("timeouts do not count as refusals and selecting every candidate is not exact",()=>{
  const calls=buildCalls(rows);
  const observations=calls.map(({id,kind,candidateId})=>({id,kind,candidateId,answer:"A",failure:null}));
  observations[3]={...observations[3],answer:"B",failure:"timeout"};
  assert.deepEqual(scoreComparison(calls,observations),{
    supported:1,supportedAccepted:1,shouldRefuse:1,correctlyRefused:0,citationSets:1,exactCitationSets:0,
    missing:1,timeout:1,malformed:0,
  });
  observations[2].answer="B";
  observations[3].failure=null;
  const exact=scoreComparison(calls,observations);
  assert.equal(exact.exactCitationSets,1);
  assert.equal(exact.correctlyRefused,1);
  observations[2].answer="B and extra";
  assert.throws(()=>scoreComparison(calls,observations),/Unconstrained answer/);
});
