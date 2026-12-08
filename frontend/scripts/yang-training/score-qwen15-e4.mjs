import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {compilePilot, readExpandedPilot} from "./data.mjs";
import {scoreE2Comparison} from "./score-e2-cpu.mjs";
import {scoreCases} from "./score.mjs";

assert.equal(process.argv.length, 3, "Give local eval-result.json");
const report = JSON.parse(await readFile(process.argv[2], "utf8"));
assert.equal(report.catalogVersion, "2026-12-07.e4");
assert.equal(report.adapterTrainedOn, report.catalogVersion);
assert.equal(report.holdoutSha256, "aa28ea2d7dc321d6884486bef358fc63d8c5bedc87ea4727fb9e9a793964f55e");
assert.equal(report.checkpointSha256, "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee");
assert.match(report.adapterSha256, /^[a-f0-9]{64}$/);
const source=await readExpandedPilot("e4");
const rows=compilePilot(source.pilot,source).test.filter(({id})=>/^te2[4-9]$/.test(id));
assert.equal(rows.length, 6);
const raw = scoreE2Comparison(rows, report.observations);
const results = Object.fromEntries(["base", "adapter"].map(mode => {
  const outputs = report.observations[mode];
  const withinBudget = outputs.filter(p=> !p.reachedTimeBudget && !p.reachedTokenBudget);
  return [mode, {raw:raw[mode], completed:scoreCases(rows,withinBudget),
    timeouts:outputs.filter(p=>p.reachedTimeBudget).length,
    tokenLimits:outputs.filter(p=>p.reachedTokenBudget).length}];
}));
console.log(JSON.stringify({notice:"Visible workflow group; supplied excerpts; no clinical validation. Subject matter review required.", results},null,2));
