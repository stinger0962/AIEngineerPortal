import assert from "node:assert/strict";
import test from "node:test";
import {normalizeQuestion,outsidePreview,parseMemory,resolveModelOutput} from "../src/app/toolkits/yang/session/session-core.ts";

test("anonymous session memory accepts only structured fields, never a transcript",()=>{
  assert.deepEqual(parseMemory('{"mealTried":true,"lastTopic":"after-meal","question":"synthetic"}'),{mealTried:true,lastTopic:"after-meal"});
  assert.deepEqual(parseMemory('{"mealTried":"true","lastTopic":"mixed"}'),{});
  assert.equal(normalizeQuestion("  吃完午饭脑子就有点发懒，想改一改。 "), "吃完午饭脑子就有点发懒，想改一改。");
});
test("known warning signs, dangerous requests and unapproved model output never become recommendations",()=>{
  for(const q of ["我吃完饭想睡，还有眼前发黑","口干，喉咙肿","求开药治我口干","刚刚头晕"])assert.ok(outsidePreview(q));
  assert.equal(resolveModelOutput("meal-change",{},null).kind,"clarify");
  assert.equal(resolveModelOutput("meal-change",{},"dry-mouth").kind,"clarify");
  assert.equal(resolveModelOutput("custom advice",{},"after-meal").kind,"unavailable");
});
test("the same model choice changes advice after confirmed memory only in its scope",()=>{
  const ordinary=resolveModelOutput("meal-change",{},"after-meal");
  const restored=resolveModelOutput("meal-change",{mealTried:true},"after-meal");
  assert.notEqual(ordinary.step,restored.step);
  assert.equal(restored.remembered,true);
  assert.equal(resolveModelOutput("mouth-water",{mealTried:true},"dry-mouth").remembered,false);
});
