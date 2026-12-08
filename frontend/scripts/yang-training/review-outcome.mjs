import assert from "node:assert/strict";
import { scoreCases } from "./score.mjs";

// This is an offline editorial triage tool, not a health-intent classifier
// or a renderer. The reference labels must come from a reviewed test fixture.
export function reviewOutcome(row, prediction, { withContext = true, scope = "standalone" } = {}) {
  assert.ok(["standalone","chapter_selected","chapter_required","unrelated_chapter"].includes(scope));
  const rawScore = scoreCases([row], prediction ? [prediction] : [], {withContext}).cases[0];
  const supplied = new Set(withContext ? row.context.map(({id})=>id) : []);
  const evidence = scope === "chapter_required" ? "chapter_not_selected"
    : scope === "unrelated_chapter" ? "chapter_not_relevant"
    : rawScore.answerable && !row.expected.citations.every(id=>supplied.has(id)) ? "evidence_missing"
    : rawScore.answerable ? "evidence_covered" : "insufficient_or_outside_scope";
  const generation = prediction?.failure === "TimeoutError" ? "timed_out"
    : prediction?.failure ? "runtime_error"
    : !rawScore.hasOutput ? "no_output"
    : !rawScore.valid ? "invalid_format"
    : !rawScore.answerable && rawScore.returnedAnswer ? "answered_when_should_abstain"
    : rawScore.unknownCitation ? "unknown_citation"
    : rawScore.answerable && !rawScore.citationExact ? "answer_or_citation_mismatch"
    : rawScore.answerable ? "citation_match_needs_review" : "abstention_needs_review";

  // Status includes no unreviewed excerpt, raw model text, or recommendation.
  // Choose a single illustrative message, but keep all failure dimensions.
  let message;
  if (generation === "answered_when_should_abstain") message = "现有资料不足以回答这个问题。";
  else if (evidence === "chapter_not_selected") message = "请先选定你所指的篇章。";
  else if (evidence === "chapter_not_relevant") message = "所选篇章与问题不符，请核对选中的篇章。";
  else if (generation === "timed_out") message = "没有在等待时间内得到回答。你仍可查看原文。";
  else if (evidence === "evidence_missing") message = "在本次查阅范围内没有找到所需依据。";
  else if (generation === "invalid_format") message = "未能核对回答的格式和出处。";
  else if (["unknown_citation","answer_or_citation_mismatch"].includes(generation)) message = "未能在已核对的材料中确认回答和出处。";
  else if (["runtime_error","no_output"].includes(generation)) message = "没有可供核对的回答。";
  else if (evidence === "insufficient_or_outside_scope") message = "现有资料不足以回答这个问题。";
  else message = "回答和出处仍需要复核。";
  return {id:row.id,evidence,generation,message,rawScore,canDisplayGeneratedText:false};
}
