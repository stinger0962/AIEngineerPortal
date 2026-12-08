import assert from "node:assert/strict";
import test from "node:test";
import {comparisonChoices} from "../src/app/toolkits/yang/reading-comparison.ts";
import {readingLabAdditions} from "../src/app/toolkits/yang/lab/catalog.ts";

test("only other visible original selections from the same book can be compared",()=>{
  const first=readingLabAdditions.find(r=>r.id==="lab-exp-bcz-pre-001");
  const other=readingLabAdditions.find(r=>r.id==="lab-exp-bcz-rules-001");
  assert.deepEqual(comparisonChoices(readingLabAdditions,first),[other]);
  assert.deepEqual(comparisonChoices(readingLabAdditions.filter(r=>r!==other),first),[]);
  assert.deepEqual(comparisonChoices([other],first),[]);
});
