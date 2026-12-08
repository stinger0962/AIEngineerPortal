import assert from "node:assert/strict";
import {mkdtemp,readFile,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import test from "node:test";
import {exportObjectives, projectObjectives, readE5Objectives, resolveSelectedSlots} from "./yang-training/split-objectives.mjs";
import {runBaseline} from "./yang-training/fit-split-baseline.mjs";

test("answerable citation labels are stable original IDs even with reordered evidence",async()=>{
  const data=await readE5Objectives();
  const case_=data.test.find(p=>p.id==="te31");
  const a=projectObjectives(case_), b=projectObjectives(case_,{reverse:true});
  assert.equal(a.route.label,"supported_lookup");
  assert.notDeepEqual(a.citation.label,b.citation.label);
  for(const {citation} of [a,b]){
    const resolved=resolveSelectedSlots(citation,citation.label);
    assert.deepEqual(resolved.sort(),[...case_.expected.citations].sort());
    for(const input of [[],["9"],["1","1"],[1],["__proto__"],null])
      assert.equal(resolveSelectedSlots(citation,input),null);
  }
});

test("citation selection never consumes refusals as answers or exports prose as labels",async()=>{
  const {train,test:workflow}=await readE5Objectives();
  const personal=workflow.find(p=>p.id==="te34");
  assert.ok(personal.context.length>0);
  const {route,citation}=projectObjectives(personal);
  assert.equal(route.label,"no_answer");
  assert.equal(citation,null);
  assert.ok(train.some(row=>row.expected.decision==="abstain"&&row.context.length===0));
  const root=await mkdtemp(join(tmpdir(),"yang-objective-tests-"));
  try{
    const first=join(root,"a"),second=join(root,"b");
    const manifest=await exportObjectives(first);
    assert.deepEqual(manifest,await exportObjectives(second));
    assert.deepEqual(await readdir(first),["citation","manifest.json","route"]);
    for(const mode of ["citation","route"]){
      assert.deepEqual(await readdir(join(first,mode)),["train.jsonl","valid.jsonl"]);
      for(const split of ["train","valid"]){
        const file=join(mode,split+".jsonl");
        const raw=await readFile(join(first,file),"utf8");
        assert.equal(raw,await readFile(join(second,file),"utf8"));
        for(const row of raw.trim().split("\n").map(JSON.parse)){
          assert.deepEqual(Object.keys(row).sort(),["label","passages","question"]);
          assert.ok(!workflow.some(test=>test.question===row.question));
          assert.ok(row.passages.every(p=>!Object.hasOwn(p,"id")&&!Object.hasOwn(p,"url")));
        }
      }
    }
    assert.equal(manifest.scopes.route.train.rows,49);
    assert.equal(manifest.scopes.citation.train.rows,55); // reorders, not new observations
  } finally {await rm(root,{recursive:true,force:true});}
});

test("fixed offline baseline reproduces its separately reported failure counts",async()=>{
  const observed=await runBaseline();
  const reported=JSON.parse(await readFile(new URL("./yang-training/split-e5-baseline-metrics.json",import.meta.url),"utf8"));
  assert.deepEqual(observed,reported);
  assert.equal(reported.workflows.lookups+reported.workflows.shouldReject,reported.workflows.rows);
  assert.ok(reported.workflows.rejected<reported.workflows.shouldReject);
});
