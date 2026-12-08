import assert from "node:assert/strict";
import test from "node:test";
import {demoTopic, resolveDemoQuestion, readDemoMemory, readingLength, updateDemoMemory} from "../src/app/toolkits/yang/lab/consult/demo-flow.ts";

test("demo recognizes only complete reviewed examples, never a mixed personal request",()=>{
  assert.equal(demoTopic("我吃完饭就容易犯困。"),"after-meal");
  assert.equal(demoTopic("我最近容易口干舌燥"),"dry-mouth");
  for(const unknown of ["饭后犯困，还快晕倒","我吃完饭后头晕，像要晕倒","口干舌燥，喉咙肿","不再口干舌燥","用什么药治口干","我容易口干"+ "啊".repeat(128),null])
    assert.equal(demoTopic(unknown),null);
});

test("memory is schema-limited, profile-isolated, editable and removable",()=>{
  const a=updateDemoMemory({},"A","concise");
  assert.deepEqual(a,{A:"concise"});
  assert.equal(readingLength("A",a),1);
  assert.equal(readingLength("B",a),2);
  const b=updateDemoMemory(a,"B","standard");
  assert.deepEqual(updateDemoMemory(b,"A","standard"),{A:"standard",B:"standard"});
  assert.deepEqual(updateDemoMemory(b,"A"),{B:"standard"});
  assert.equal(readingLength("A",updateDemoMemory(b,"A")),2);
  assert.deepEqual(readDemoMemory('{"A":"private text","B":"concise","transcript":"sample"}'),{B:"concise"});
  assert.deepEqual(readDemoMemory('{"A":{"raw":"sample"}}'),{});
});

test("ordinary synthetic avoidances change only the matching profile's reviewed food example",async()=>{
  const {readFoodMemory,selectFoodExample,updateFoodMemory}=await import("../src/app/toolkits/yang/lab/consult/food-memory.ts");
  const selected=updateFoodMemory({},"A","soy");
  assert.equal(selectFoodExample("after-meal",selected,"A").selected.label,"鸡蛋");
  assert.equal(selectFoodExample("after-meal",selected,"A").used,"soy");
  assert.equal(selectFoodExample("after-meal",selected,"B").selected.label,"豆腐");
  assert.equal(selectFoodExample("after-meal",updateFoodMemory(selected,"A","egg"),"A").selected.label,"豆腐");
  assert.equal(selectFoodExample("after-meal",updateFoodMemory(selected,"A"),"A").used,undefined);
  assert.equal(selectFoodExample(null,selected,"A"),null);
  assert.equal(selectFoodExample("dry-mouth",selected,"A"),null);
  assert.deepEqual(readFoodMemory('{"A":"soy","B":"我对鸡蛋过敏","raw":"private"}'),{A:"soy"});
});

test("ambiguous shorthand gets exactly one clarification; mixed warning signs don't get wellness",()=>{
  for(const input of ["晕碳","吃完饭有点晕碳？","飯後暈碳"])
    assert.deepEqual(resolveDemoQuestion(input),{kind:"clarify"});
  assert.deepEqual(resolveDemoQuestion("午饭后只想睡，不是头晕"),{kind:"reviewed",topic:"after-meal"});
  for(const input of ["晕碳，还眼前发黑","饭后犯困之后差点摔倒","饭后很晕","吃完饭有点晕碳，帮我开药"])
    assert.deepEqual(resolveDemoQuestion(input),{kind:"outside"});
});

test("confirmed observation affects only the same profile's matching follow-up",async()=>{
  const {readObservations,withObservation,observationFollowup}=await import("../src/app/toolkits/yang/lab/consult/observation-memory.ts");
  const mem=withObservation({},"A","no-difference");
  assert.match(observationFollowup("after-meal",mem,"A").headline,/不用一再减饭量/u);
  assert.equal(observationFollowup("after-meal",mem,"B"),null);
  assert.equal(observationFollowup("dry-mouth",mem,"A"),null);
  assert.equal(observationFollowup(null,mem,"A"),null);
  assert.match(observationFollowup("after-meal",withObservation(mem,"A","less-sleepy"),"A").note,/不能说明原因/u);
  assert.equal(observationFollowup("after-meal",withObservation(mem,"A"),"A"),null);
  assert.deepEqual(readObservations('{"A":"我的病历","B":"less-sleepy"}'),{B:"less-sleepy"});
});

test("a complete fictional update proposes only an enum; mixed or risky text cannot propose a save",()=>{
  assert.deepEqual(resolveDemoQuestion("午饭少吃一点，还是一样困。"),{kind:"observation",outcome:"no-difference"});
  assert.deepEqual(resolveDemoQuestion("午饭少吃一点，那次没那么困"),{kind:"observation",outcome:"less-sleepy"});
  assert.deepEqual(resolveDemoQuestion("午饭少吃一点，还是一样困，还快晕倒"),{kind:"outside"});
  assert.deepEqual(resolveDemoQuestion("别记：午饭少吃一点，还是一样困"),{kind:"outside"});
  assert.equal(demoTopic("午饭少吃一点，还是一样困"),null);
});
