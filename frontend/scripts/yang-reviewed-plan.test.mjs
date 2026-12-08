import assert from "node:assert/strict";
import test from "node:test";
import {reviewedPlanInput,useReviewedPlan} from "../src/app/toolkits/yang/lab/consult/reviewed-plan.ts";
import {wellnessTopics} from "../src/app/toolkits/yang/lab/consult/topics.ts";

test("there is no model request for unconfirmed, out-of-scope, or mismatched topics",()=>{
  for(const decision of [{kind:"clarify"},{kind:"outside"}]){
    const input=reviewedPlanInput(decision,"meal-adjustment");
    assert.equal(input,null);
    assert.equal(useReviewedPlan(input,"first"),null);
  }
  assert.equal(reviewedPlanInput({kind:"reviewed",topic:"after-meal"},"drink-at-meal"),null);
  assert.equal(reviewedPlanInput({kind:"reviewed",topic:"dry-mouth"},"my health record"),null);
});

test("the request is a public allowlist projection and response can use only canonical text and sources",()=>{
  const input=reviewedPlanInput({kind:"reviewed",topic:"dry-mouth",profile:"SYNTHETIC-PROFILE",text:"SYNTHETIC-RAW"},"dry-mouth-comfort",true);
  assert.deepEqual(Object.keys(input).sort(),["choices","objective","topic"]);
  assert.doesNotMatch(JSON.stringify(input),/SYNTHETIC-PROFILE|SYNTHETIC-RAW/);
  assert.deepEqual(input.choices.map(x=>x.id),["second","first"]);
  const card=wellnessTopics["dry-mouth"];
  assert.deepEqual(useReviewedPlan(input,"second"),
    {status:"selected",id:"second",text:card.steps[1],source:card.source,boundary:card.boundary});
  for(const value of [null,"new-id","second\n买药",["second"],{id:"second",url:"https://example.com"}]){
    const result=useReviewedPlan(input,value);
    assert.equal(result.status,"fallback");
    assert.equal(result.text,card.steps[0]);
    assert.equal(result.source,card.source);
    assert.equal(result.boundary,card.boundary);
  }
});
