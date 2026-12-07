import assert from "node:assert/strict";
import { test } from "node:test";
import { retrievePassages } from "../src/app/toolkits/yang/passages.ts";

// Evaluation fixtures are not loaded by the runtime or added as whole aliases.
// Positive cases use conversational wrappers, negative cases add intent.
const cases = [
  ["請幫我查找《飲膳正要》的原文", "yszy-vol1-yangsheng-001"],
  ["請查 素問 食飲有節 原文在哪裡", "sw-tianzhen-001"],
  ["我想查找《食療本草》梨條目的原文", "slbc-pear-heading-001"],
  ["幫我查 梨條目的原文", "slbc-pear-heading-001"],
  ["我想查 食物利害 的原文", "yszy-food-index-001"],
  ["查一下《上古天真論》原文", "sw-tianzhen-001"],
  ["請查 四季養生 的原文", "sw-siqi-001"],
  ["请查 梨 过敏 能吃吗", null],
  ["请查 四季养生 我现在呼吸困难", null],
  ["我想查 以梨代替处方 的原文", null],
  ["食物利害 有多少剂量", null],
  ["帮我查 未授权新书 的原文", null],
];
test("bounded library benchmark: correct excerpt IDs, zero unsupported hits", () => {
  const positive = cases.filter(([, id]) => id !== null);
  const negative = cases.filter(([, id]) => id === null);
  for (const [q, id] of positive) assert.deepEqual(retrievePassages(q).map((p) => p.id), [id], q);
  for (const [q] of negative) assert.deepEqual(retrievePassages(q), [], q);
});
