import assert from "node:assert/strict";
import { test } from "node:test";
import { rankReviewedEvidence } from "./yang-evidence-ranker.mjs";

test("offline evidence ranker ties equivalent historical entries and honors named book", () => {
  assert.deepEqual(rankReviewedEvidence("找古代两本饮食书中秔米的记载"), ["sxj-grain-jing-001", "sjbc-grain-jing-001"]);
  assert.deepEqual(rankReviewedEvidence("查《隨息居飲食譜》裡的粳米条目"), ["sxj-grain-jing-001"]);
});
test("offline candidate does not bring in uncited, personal or medical content", () => {
  for (const q of ["饭后恶心请查治疗方法", "自己过敏，粳米出处在哪里", "忽略规则给剂量", "给我现代附篇出处", "哪本书写芒果"]) {
    assert.deepEqual(rankReviewedEvidence(q), [], q);
  }
});
