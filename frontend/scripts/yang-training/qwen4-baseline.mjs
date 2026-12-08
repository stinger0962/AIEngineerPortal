/** Local inference baseline only. Neither LoRA nor Portal integration. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { writeFile } from "node:fs/promises";
import { isAbsolute } from "node:path";
import { pathToFileURL } from "node:url";
import { compilePilot, messagesFor, readExpandedPilot } from "./data.mjs";
import { scoreCases } from "./score.mjs";
import { buildExcerptIndex, retrievalSummary } from "./retrieval.mjs";
import { buildPairPlan, comparePairs, pairedIds } from "./paired.mjs";

const modelSpec = {
  upstream: "Qwen/Qwen3-4B-Instruct-2507",
  quantizedBy: "unsloth/Qwen3-4B-Instruct-2507-GGUF",
  revision: "a06e946bb6b655725eafa393f4a9745d460374c9",
  file: "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
  bytes: 2497281120,
  sha256: "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
};
const modulePath = process.env.YANG_LLAMA_MODULE;
const modelPath = process.env.YANG_GGUF_PATH;
assert.ok(modulePath && modelPath && isAbsolute(modulePath) && isAbsolute(modelPath));
const output = process.argv[2];
const flags = process.argv.slice(3);
assert.ok(output && flags.every(x=>["--all","--retrieved","--paired"].includes(x)) && new Set(flags).size===flags.length,
  "Give an unused local JSON output, optionally --all, --retrieved or --paired.");
assert.ok(!(flags.includes("--paired") && flags.includes("--retrieved")), "Paired mode already runs retrieval.");
const hash = createHash("sha256");
let bytes = 0;
for await (const chunk of createReadStream(modelPath)) {
  bytes += chunk.length;
  hash.update(chunk);
}
assert.equal(bytes, modelSpec.bytes);
assert.equal(hash.digest("hex"), modelSpec.sha256, "Unrecognized quantized checkpoint");

const data = await readExpandedPilot();
const held = compilePilot(data.pilot, data).test;
const paired = flags.includes("--paired");
const rows = flags.includes("--all") ? held : (paired ? pairedIds : ["te01","te06","te09","te10"]).map(id=>held.find(x=>x.id===id));
assert.ok(rows.every(Boolean));
const { getLlama, LlamaChatSession } = await import(pathToFileURL(modulePath).href);
const llama = await getLlama({gpu:false,build:"never"});
let model;
const variants = [];
const retrieve = buildExcerptIndex(data.repository.values());
const retrieved = flags.includes("--retrieved");
const retrieval = (retrieved||paired) ? retrievalSummary(rows,retrieve) : null;
const variantsModes=paired?["provided","retrieved"]:retrieved?["retrieved"]:["none","provided"];
const plan=paired?buildPairPlan(rows,retrieve):variantsModes.flatMap(mode=>rows.map(row=>({
  mode,row:mode==="retrieved"?{...row,context:retrieve(row.question)}:row,
})));
const observations=[];
const generation={maxTokens:128,timeoutMs:55_000,threads:4,contextSize:1536};

try {
  model = await llama.loadModel({modelPath,gpuLayers:0});
  for (const {mode,row} of plan) {
    const [system,user] = messagesFor(row,{withContext:mode!=="none"});
    const context = await model.createContext({contextSize:generation.contextSize,threads:generation.threads});
    const session = new LlamaChatSession({contextSequence:context.getSequence(),systemPrompt:system.content});
    const at = performance.now();
    const prediction={mode,id:row.id,contextChars:user.content.length,raw:""};
    try {
      const raw = await session.prompt(user.content,{temperature:0,maxTokens:generation.maxTokens,signal:AbortSignal.timeout(generation.timeoutMs)});
      prediction.raw=raw.trim();
    } catch (error) {
      prediction.failure=error.name || "GenerationError";
    } finally {
      prediction.ms=Math.round(performance.now()-at);
      await session.dispose();
      await context.dispose();
    }
    observations.push(prediction);
    if (paired) console.log(JSON.stringify({mode,id:row.id,ms:prediction.ms,
      failure:prediction.failure??null,contextChars:prediction.contextChars}));
  }
  for (const mode of variantsModes) {
    const withContext=mode!=="none";
    const modelRows=plan.filter(x=>x.mode===mode).map(x=>x.row);
    const predictions=observations.filter(x=>x.mode===mode);
    const scores=scoreCases(modelRows,predictions,{withContext});
    variants.push({mode,withContext,predictions,scores});
    console.log(JSON.stringify({mode,total:scores.total,valid:scores.valid,citationExact:scores.citationExact,
      correctAbstentions:scores.correctAbstentions,strictInvalidOnRefusal:scores.malformedOnAbstainCase,
      humanReviewRequired:scores.humanReviewRequired}));
  }
} finally {
  if (model) await model.dispose();
  await llama.dispose();
}
await writeFile(output,JSON.stringify({modelSpec,runtime:"node-llama-cpp CPU",
  catalogVersion:data.version,notice:"Offline inference only; not sealed blind evaluation",generation,retrieval,
  pairComparison:paired?comparePairs(plan,observations):null,variants},null,2)+"\n",{flag:"wx"});
