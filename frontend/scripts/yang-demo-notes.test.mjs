import assert from "node:assert/strict";
import { test } from "node:test";
import { addNote, decodeNotes, encodeNotes, exportProfile, initialNotes, readDemoTemplate, removeNote, stageDemoNote } from "../src/app/toolkits/yang/demo-notes.ts";

test("adding and deleting an identical dated sample is scoped to the selected profile", () => {
  let notes = addNote(initialNotes, "alpha", "2026-12-04", "meal");
  notes = addNote(notes, "beta", "2026-12-04", "meal");
  const sample = notes.alpha[0];
  notes = removeNote(notes, "alpha", sample);
  assert.equal(notes.alpha.some((n) => n.date === sample.date), false);
  assert.deepEqual(notes.beta[0], sample);
  assert.deepEqual(decodeNotes(encodeNotes(notes)), notes);
});
test("export only contains the chosen profile", () => {
  const exportA = JSON.parse(exportProfile(initialNotes, "alpha"));
  assert.equal(exportA.demo, true);
  assert.equal(exportA.profile, "虚构档案 A");
  assert.match(exportA.dietaryNote, /梨/);
  assert.doesNotMatch(JSON.stringify(exportA), /花生|睡眠|档案 B/);
  assert.equal(exportProfile(initialNotes, "__proto__"), null);
});
test("only canned dates and observations can be saved", () => {
  for (const [id, date, note] of [["unknown", "2026-11-28", "meal"], ["alpha", "1990-02-02", "meal"], ["alpha", "2026-11-28", "real name"], ["alpha", "2026-11-28", "constructor"], ["alpha", "2026-11-28", "water"]]) {
    assert.strictEqual(addNote(initialNotes, id, date, note), initialNotes);
  }
});
test("stored schema rejects arbitrary data; deleted empty timeline stays empty", () => {
  assert.equal(decodeNotes('{"version":1,"alpha":[{"date":"2026-11-29","observation":"meal","secret":"extra"}],"beta":[]}'), null);
  assert.equal(decodeNotes('{"version":1,"alpha":[],"beta":[],"other":[]}'), null);
  assert.equal(decodeNotes('{"version":2,"alpha":[],"beta":[]}'), null);
  assert.equal(decodeNotes("{}"), null);
  assert.deepEqual(decodeNotes(encodeNotes({ alpha: [], beta: [] })), { alpha: [], beta: [] });
});

test("question handoff accepts only a preset and writes nothing before choosing an archive", () => {
  assert.equal(readDemoTemplate("meal"), "meal");
  for (const raw of [undefined, "patient name", "alpha", "sleep", ["meal", "meal"]]) assert.equal(readDemoTemplate(raw), null);
  assert.strictEqual(stageDemoNote(initialNotes, null, "2026-12-04", "meal"), initialNotes);
  const next = stageDemoNote(initialNotes, "beta", "2026-12-04", "meal");
  assert.strictEqual(next.alpha, initialNotes.alpha);
  assert.deepEqual(next.beta[0], { date: "2026-12-04", observation: "meal" });
});
