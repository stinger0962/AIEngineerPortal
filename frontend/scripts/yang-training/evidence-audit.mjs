import assert from "node:assert/strict";
import { parseAnswer } from "./score.mjs";

// Offline audit. This does not repair schema or assert that a quoted source
// substantiates a generated claim. It never returns generated text.
export function auditEvidence(raw, sources) {
  const parsed = parseAnswer(raw);
  if (!parsed) return {structure:"invalid", provenance:"not_checked"};
  if (parsed.decision === "abstain") return {structure:"valid",provenance:"not_applicable"};
  if (!parsed.citations.length) return {structure:"valid",provenance:"missing_citations"};
  const allow = new Set(sources.map(({id})=>id));
  if (parsed.citations.some(id=>!allow.has(id)))
    return {structure:"valid",provenance:"citation_out_of_scope"};
  return {structure:"valid",provenance:"known_citations_claim_unverified"};
}

// A mock can identify passage IDs, but cannot write, summarize or change the
// excerpt. Reader-scope approval comes from a reviewed lab fixture, not the
// generator. Not a detector for unreviewed health prompts.
export function providerExcerptCards(sources, catalogueVersion, proposed, {reviewedLookup=false}={}) {
  const empty = status => ({status,cards:[],generatedTextShown:false});
  if (!reviewedLookup) return empty("lookup_not_approved");
  if (!proposed || Object.getPrototypeOf(proposed)!==Object.prototype ||
     Object.keys(proposed).sort().join(",")!=="ids,version" ||
     !Array.isArray(proposed.ids) || proposed.ids.length<1 || proposed.ids.length>4 ||
     !proposed.ids.every(id=>typeof id==="string"&&id.length<=80) ||
     new Set(proposed.ids).size!==proposed.ids.length) return empty("bad_selection");
  if (proposed.version!==catalogueVersion) return empty("stale_selection");
  const known=new Map(sources.map(p=>[p.id,p]));
  assert.equal(known.size,sources.length,"Duplicate trusted candidate.");
  if (!proposed.ids.every(id=>known.has(id))) return empty("citation_out_of_scope");
  const cards=proposed.ids.map(id=>{
    const {title,chapter,edition,excerpt,url}=known.get(id);
    return {id,title,chapter,edition,excerpt,url};
  });
  return {status:"catalogue_excerpts_only",cards,generatedTextShown:false};
}
