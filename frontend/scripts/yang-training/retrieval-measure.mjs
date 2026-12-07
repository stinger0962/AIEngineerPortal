import { readFile } from "node:fs/promises";
import { compilePilot, readExpandedPilot } from "./data.mjs";
import { buildExcerptIndex, retrievalSummary } from "./retrieval.mjs";
const d = await readExpandedPilot();
const retrieve = buildExcerptIndex(d.repository.values());
const challenge = JSON.parse(await readFile(new URL("./retrieval-challenge.json",import.meta.url),"utf8"))
  .map(({id,question,citations})=>({id,question,expected:{citations}}));
console.log(JSON.stringify({
  catalogVersion:d.version,
  method:"offline lexical top four; gold context never passed to retriever",
  pilot:retrievalSummary(compilePilot(d.pilot,d).test,retrieve),
  questionChallenge:retrievalSummary(challenge,retrieve)
},null,2));
