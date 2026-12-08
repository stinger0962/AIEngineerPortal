import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { compilePilot, readExpandedPilot } from "./data.mjs";
import { buildExcerptIndex, retrievalSummary } from "./retrieval.mjs";
import { indexSelectedChapters, scopeExperiment } from "./selected-scope.mjs";
const flag = process.argv[2];
assert.ok(process.argv.length === 2 || process.argv.length === 3 && ["--e2","--e3"].includes(flag), "Use no flag (e1), --e2, or --e3.");
const d = await readExpandedPilot(flag ? flag.slice(2) : "e1");
const retrieve = buildExcerptIndex(d.repository.values());
const challenge = JSON.parse(await readFile(new URL("./retrieval-challenge.json",import.meta.url),"utf8"))
  .map(({id,question,citations})=>({id,question,expected:{citations}}));
const pilotRows = compilePilot(d.pilot,d).test;
let revisions = {};
if (flag === "--e2") {
  const e1 = await readExpandedPilot();
  const existingIds = new Set(compilePilot(e1.pilot,e1).test.map(({id})=>id));
  const newRows = pilotRows.filter(({id})=>!existingIds.has(id));
  const scopes = JSON.parse(await readFile(new URL("./selected-scope-e2.json",import.meta.url),"utf8"));
  assert.equal(scopes.version,d.version,"Chapter choices must match the measured catalogue.");
  revisions = {
    priorHoldoutAgainstE2: retrievalSummary(pilotRows.filter(({id})=>existingIds.has(id)),retrieve),
    newHoldoutAgainstE2: retrievalSummary(newRows,retrieve),
    explicitChapterTrial: {
      notice: scopes.notice,
      ...scopeExperiment(newRows,retrieve,indexSelectedChapters(d.repository.values(),d.version),scopes.cases),
    },
  };
} else if (flag === "--e3") {
  const prior=await readExpandedPilot("e2");
  const priorRows=compilePilot(prior.pilot,prior).test;
  const existingIds=new Set(priorRows.map(({id})=>id));
  revisions={
    priorHoldoutAgainstE2: retrievalSummary(priorRows,buildExcerptIndex(prior.repository.values())),
    priorHoldoutAgainstE3: retrievalSummary(pilotRows.filter(({id})=>existingIds.has(id)),retrieve),
    newHoldoutAgainstE3: retrievalSummary(pilotRows.filter(({id})=>!existingIds.has(id)),retrieve),
  };
}
console.log(JSON.stringify({
  catalogVersion:d.version,
  method:"offline lexical top four; gold context never passed to retriever",
  pilot:retrievalSummary(pilotRows,retrieve),
  ...revisions,
  questionChallenge:retrievalSummary(challenge,retrieve)
},null,2));
