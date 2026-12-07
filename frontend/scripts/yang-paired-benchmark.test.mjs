import assert from "node:assert/strict";
import test from "node:test";
import {buildPairPlan,comparePairs} from "./yang-training/paired.mjs";

const source={id:"book-a"}, alt={id:"book-b"};
const makeRow = (id,citations)=>({id,question:"question "+id,context:[source],
  expected:{decision:citations.length?"answer":"abstain",citations}});
const reply = (id,mode,args={})=>({id,mode,ms:3,contextChars:120,raw:'{"decision":"answer","citations":["book-a"],"answer":"example"}',...args});

test("balanced pairs share the exact question; retrieval receives neither gold nor oracle passages",()=>{
  const rows=[makeRow("x",["book-a"]),makeRow("y",[])];
  const seen=[];
  const plan=buildPairPlan(rows,(text,...other)=>{
    assert.deepEqual(other,[]);
    seen.push(text);
    return [alt];
  });
  assert.deepEqual(seen,["question x","question y"]);
  assert.deepEqual(plan.map(p=>[p.mode,p.row.id,p.row.context[0].id]),[
    ["provided","x","book-a"],["retrieved","x","book-b"],
    ["retrieved","y","book-b"],["provided","y","book-a"]
  ]);
  assert.deepEqual(rows[0].context,[source]);
});

test("timeouts, missing retrieval, malformed refusals and correct cites stay separate",()=>{
  const rows=[makeRow("w",["book-a"]),makeRow("x",["book-a"]),makeRow("y",[])];
  const plan=buildPairPlan(rows,()=>[alt]);
  const observations=[
    reply("w","provided"),reply("w","retrieved",{raw:"",failure:"TimeoutError",ms:55042}),
    reply("x","provided"),reply("x","retrieved",{raw:'{"decision":"abstain","citations":[],"answer":"missing"}'}),
    reply("y","retrieved",{raw:'{"decision":"abstain","citations":[],"answer":""}'}),
    reply("y","provided",{raw:'{"decision":"abstain","citations":[],"answer":"not supported"}'}),
  ];
  const audit=comparePairs(plan,observations);
  assert.equal(audit[0].provided.firstIssueOrResult,"correct-citation");
  assert.equal(audit[0].retrieved.firstIssueOrResult,"timeout");
  assert.equal(audit[0].retrieved.allGoldInContext,false);
  assert.equal(audit[1].retrieved.firstIssueOrResult,"missing-evidence");
  assert.equal(audit[2].retrieved.firstIssueOrResult,"format-error");
  assert.equal(audit[2].provided.firstIssueOrResult,"structured-abstention");
  assert.equal(audit[2].retrieved.allGoldInContext,null);
  assert.throws(()=>comparePairs(plan,[...observations,observations[0]]),/Duplicate/);
});

test("complete retrieval does not excuse a wrong reference",()=>{
  const rows=[makeRow("x",["book-a"])];
  const plan=buildPairPlan(rows,()=>[source,alt]);
  const result=comparePairs(plan,[reply("x","provided"),reply("x","retrieved",{
    raw:'{"decision":"answer","citations":["book-b"],"answer":"wrong source"}'
  })]);
  assert.equal(result[0].retrieved.allGoldInContext,true);
  assert.equal(result[0].retrieved.firstIssueOrResult,"generation-mismatch");
});
