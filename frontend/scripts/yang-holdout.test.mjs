import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { resolveQuestion } from "../src/app/toolkits/yang/resolve-question.ts";

const inputs = JSON.parse(readFileSync(new URL("./fixtures/yang-holdout.json", import.meta.url), "utf8"));
test("prior coverage cases retain fixes and show safe abstentions", () => {
  let supported = 0;
  let match = 0;
  let abstainedCorrectly = 0;
  const missed = [];
  for (const { question, mode, sources } of inputs) {
    const found = resolveQuestion(question);
    const citations = found.citations.map((s) => s.id ?? s.title);
    if (mode === "no-match") {
      assert.equal(found.mode, mode, question);
      assert.deepEqual(citations, [], question);
      assert.equal(found.demoTemplate, undefined, question);
      abstainedCorrectly++;
    } else {
      supported++;
      if (found.mode === "no-match") { missed.push(question); continue; }
      assert.equal(found.mode, mode, question);
      assert.deepEqual(citations, sources, question);
      match++;
    }
  }
  console.log(JSON.stringify({ supported, match, abstainedCorrectly, missed }));
  assert.equal(match, supported, "known phrasing gaps must not regress");
});
