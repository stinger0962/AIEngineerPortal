import assert from "node:assert/strict";
import { test } from "node:test";
import { explainClassicalPhrase } from "../src/app/toolkits/yang/classical-explanations.ts";
import { passages } from "../src/app/toolkits/yang/passages.ts";

test("classical explanation accepts alternate phrasing and preserves both editions for the same passage", () => {
  for (const q of ["食飲有節、起居有常是什麼意思？", "請幫我解釋起居有常", "饮食有节的含义是什么？"]) {
    const result = explainClassicalPhrase(q);
    assert.deepEqual(result.citations, [passages.routine, passages.diet]);
    assert.match(result.note, /不是给个人/);
  }
});
test("explanations identify classification and historical context, not treatments", () => {
  assert.strictEqual(explainClassicalPhrase("請解釋「梨屬寒」").citations[0], passages.pear);
  assert.strictEqual(explainClassicalPhrase("春夏養陽，秋冬養陰怎麼理解？").citations[0], passages.seasonal);
});
test("personal, unsupported and mixed interpretations abstain", () => {
  for (const q of [
    "书里说梨寒我吃了喉咙紧是什么意思",
    "请解释梨寒，我对梨过敏还能吃吗",
    "解释一下口干阴虚给我配个方",
    "四季养生对我的糖尿病怎么理解",
    "食饮有节",
    "处方剂量是什么意思",
    "食饮有节是什么意思" + " ".repeat(161),
  ]) assert.equal(explainClassicalPhrase(q), null, q);
});
