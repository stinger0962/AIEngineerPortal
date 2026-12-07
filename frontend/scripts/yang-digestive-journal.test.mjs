import assert from "node:assert/strict";
import test from "node:test";
import { digestiveJournal } from "../src/app/toolkits/yang/digestive-journal.ts";

test("counts observed days, leaving missing dates distinct from no discomfort", () => {
  const a = digestiveJournal("alpha");
  assert.equal(a.days.length, 7);
  assert.equal(a.loggedDays, 4);
  assert.equal(a.discomfortDays, 2);
  assert.equal(a.days.filter(({entry}) => !entry).length, 3);
  assert.equal(a.days[0].date, "2026-12-04");
  assert.equal(a.days[0].entry.afterMeal, "comfortable");
});

test("selection isolates summaries and invalid selections have no data", () => {
  assert.equal(digestiveJournal(null), null);
  assert.equal(digestiveJournal("constructor"), null);
  const b = digestiveJournal("beta");
  assert.equal(b.loggedDays, 2);
  assert.equal(b.discomfortDays, 0);
  assert.deepEqual(b.days.filter(({entry}) => entry).map(({date}) => date), ["2026-12-01", "2026-11-29"]);
});
