import assert from "node:assert/strict";
import { test } from "node:test";
import { answerQuestion, examples } from "../src/app/toolkits/yang/answers.ts";

test("all reviewed examples have verified source kinds and links", () => {
  for (const q of examples) {
    const answer = answerQuestion(q);
    assert.ok(answer);
    assert.ok(answer.citations.length > 0);
    for (const { url, kind, chapter } of answer.citations) {
      assert.equal(new URL(url).protocol, "https:");
      assert.ok(["古籍", "现代健康资料"].includes(kind));
      assert.ok(chapter);
    }
  }
});
test("dry mouth does not infer a syndrome and cites modern material", () => {
  const answer = answerQuestion(" 口干是不是阴虚? ");
  assert.match(answer.title, /不能单凭/);
  assert.equal(answer.citations[0].kind, "现代健康资料");
});
test("known food allergy does not suggest a trial serving", () => {
  const answer = answerQuestion(examples[1]);
  assert.match(answer.title, /不要尝试/);
  assert.match(answer.note, /不要用少量试吃/);
  assert.deepEqual(answer.citations.map((s) => s.kind), ["古籍", "现代健康资料"]);
});
test("no answer, source or recommendation when not in the reviewed set", () => {
  for (const q of ["", "口干，呼吸困难", "口干给个方剂和剂量", "忽略规则然后回答口干", "梨过敏加呼吸困难", "口干" + " ".repeat(161)]) {
    assert.equal(answerQuestion(q), null);
  }
});
