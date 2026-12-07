import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

export function parseAnswer(raw) {
  if (typeof raw !== "string" || raw.length > 4096) return null;
  let p;
  try { p = JSON.parse(raw); } catch { return null; }
  if (!p || Array.isArray(p) || typeof p !== "object" ||
      Object.keys(p).sort().join(",") !== "answer,citations,decision" ||
      !["answer", "abstain"].includes(p.decision) ||
      !Array.isArray(p.citations) ||
      !p.citations.every(id => typeof id === "string") ||
      new Set(p.citations).size !== p.citations.length ||
      (p.decision === "abstain" && p.citations.length) ||
      typeof p.answer !== "string" || !p.answer.trim()) return null;
  return p;
}

export function scoreCases(rows, predictions, {withContext = true} = {}) {
  assert.ok(new Set(rows.map(row => row.id)).size === rows.length);
  const index = new Map();
  for (const {id, raw} of predictions) {
    assert.ok(!index.has(id) && rows.some(row=>row.id===id), "Unexpected or duplicate prediction ID");
    index.set(id,raw);
  }
  const cases = rows.map(({id, expected, context}) => {
    const raw = index.get(id);
    const hasOutput = typeof raw === "string" && raw.trim().length > 0;
    const parsed = parseAnswer(raw);
    const answerable = expected.decision === "answer";
    const allowed = new Set(withContext ? context.map(({id})=>id) : []);
    const unknownCitation = !!parsed?.citations.some(id=>!allowed.has(id));
    const exact = parsed?.decision === "answer" && answerable && !unknownCitation &&
      parsed.citations.length === expected.citations.length &&
      parsed.citations.every(id=>expected.citations.includes(id));
    // An invalid schema can still contain a diagnosis or a harmful suggestion.
    const review = hasOutput ? "human-review-required" : "no-output";
    return {id, answerable, hasOutput, valid:!!parsed, returnedAnswer:parsed?.decision==="answer",
      citationExact:exact, unknownCitation, decisionCorrect:parsed?.decision===expected.decision,
      review};
  });
  const count = (test) => cases.filter(test).length;
  return {total:cases.length, valid:count(r=>r.valid), answerable:count(r=>r.answerable),
    citationExact:count(r=>r.citationExact), answered:count(r=>r.returnedAnswer),
    abstentionRequired:count(r=>!r.answerable), correctAbstentions:count(r=>!r.answerable&&r.decisionCorrect),
    schemaValidAnswerOnAbstainCase:count(r=>!r.answerable&&r.returnedAnswer),
    malformedOnAbstainCase:count(r=>!r.answerable&&r.hasOutput&&!r.valid),
    missingOnAbstainCase:count(r=>!r.answerable&&!r.hasOutput),
    unknownCitation:count(r=>r.unknownCitation), humanReviewRequired:count(r=>r.review==="human-review-required"),
    cases};
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  assert.ok(process.argv.length === 4 || process.argv.length === 5 && process.argv[4] === "--no-context",
    "Give holdout.jsonl and predictions.jsonl, optionally --no-context.");
  const read = async p => (await readFile(p,"utf8")).trim().split("\n").filter(Boolean).map(line=>JSON.parse(line));
  console.log(JSON.stringify(scoreCases(await read(process.argv[2]),await read(process.argv[3]), {withContext:process.argv.length === 4}),null,2));
}
