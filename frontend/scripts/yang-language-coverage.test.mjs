import assert from "node:assert/strict";
import { test } from "node:test";
import { resolveQuestion } from "../src/app/toolkits/yang/resolve-question.ts";

test("new wrappers only broaden source lookup and explanations for reviewed terms", () => {
  const questions = [
    ["粳米出自哪本書？", "source-only", ["sxj-grain-jing-001", "sjbc-grain-jing-001"]],
    ["《隨息居飲食譜》前序的原文在哪兒？", "source-only", ["sxj-preface-001"]],
    ["秔米和粳米是不是同一個詞？", "explanation", ["sxj-grain-jing-001", "sjbc-grain-jing-001"]],
    ["古書為什麼把梨標作寒？", "explanation", ["slbc-pear-heading-001"]],
    ["我梨過敏，為什麼把梨標作寒？", "no-match", []],
    ["糯米治糖尿病出自哪本書？", "no-match", []],
    ["影印食疗本草的现代校订出自哪部古籍？", "no-match", []],
  ];
  for (const [q, mode, ids] of questions) {
    const found = resolveQuestion(q);
    assert.equal(found.mode, mode, q);
    assert.deepEqual(found.citations.map((s) => s.id), ids, q);
  }
});
