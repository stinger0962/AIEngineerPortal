import assert from "node:assert/strict";
import { test } from "node:test";
import { catalogEntries, passages, retrievePassages } from "../src/app/toolkits/yang/passages.ts";
import { explainClassicalPhrase } from "../src/app/toolkits/yang/classical-explanations.ts";

test("five book catalog contains ten individually identified excerpts", () => {
  assert.equal(new Set(catalogEntries.map(({ title }) => title)).size, 5);
  assert.equal(catalogEntries.length, 10);
  assert.equal(new Set(catalogEntries.map(({ id }) => id)).size, 10);
});
test("grain lookup handles archaic spellings with different sources", () => {
  for (const q of ["粳米", "秔米", "請查找《秔米》的原文"]) {
    assert.deepEqual(retrievePassages(q), [passages.suiJing, passages.jianJing]);
  }
  assert.deepEqual(retrievePassages("請查《隨息居飲食譜》穀食類的原文"), [passages.suiJing, passages.suiXian, passages.suiNuo]);
  assert.deepEqual(retrievePassages("秈米"), [passages.suiXian]);
  assert.deepEqual(retrievePassages("《食鑑本草》 粳米"), [passages.jianJing]);
});
test("source comparison is historical only; dietary or treatment requests abstain", () => {
  assert.deepEqual(explainClassicalPhrase("秔米和粳米有什么区别？")?.citations, [passages.suiJing, passages.jianJing]);
  for (const q of ["粳米能不能治我的口干", "想用糯米代替处方", "请查找粳米我有过敏能吃吗"]) {
    assert.equal(explainClassicalPhrase(q), null);
    assert.deepEqual(retrievePassages(q), []);
  }
});
