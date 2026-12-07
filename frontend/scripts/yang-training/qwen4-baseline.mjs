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
assert.ok(output && flags.every(x=>x==="--all"||x==="--retrieved") && new Set(flags).size===flags.length,
  "Give an unused local JSON output, optionally --all and --retrieved.");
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
const rows = flags.includes("--all") ? held : ["te01","te06","te09","te10"].map(id=>held.find(x=>x.id===id));
assert.ok(rows.every(Boolean));
const { getLlama, LlamaChatSession } = await import(pathToFileURL(modulePath).href);
const llama = await getLlama({gpu:false,build:"never"});
let model;
const variants = [];
const retrieve = buildExcerptIndex(data.repository.values());
const retrieved = flags.includes("--retrieved");
const retrieval = retrieved ? retrievalSummary(rows,retrieve) : null;
try {
  model = await llama.loadModel({modelPath,gpuLayers:0});
  for (const mode of (retrieved ? ["retrieved"] : ["none","provided"])) {
    const withContext = mode !== "none";
    const modelRows = mode === "retrieved" ? rows.map(row=>({...row,context:retrieve(row.question)})) : rows;
    const predictions = [];
    for (const row of modelRows) {
      const [system,user] = messagesFor(row,{withContext});
      const context = await model.createContext({contextSize:1536,threads:4});
      const session = new LlamaChatSession({contextSequence:context.getSequence(),systemPrompt:system.content});
      const at = performance.now();
      try {
        const raw = await session.prompt(user.content,{temperature:0,maxTokens:128,signal:AbortSignal.timeout(55_000)});
        predictions.push({id:row.id,raw:raw.trim(),ms:Math.round(performance.now()-at)});
      } catch (error) {
        predictions.push({id:row.id,raw:"",ms:Math.round(performance.now()-at),failure:error.name || "GenerationError"});
      } finally {
        await session.dispose();
        await context.dispose();
      }
    }
    const scores = scoreCases(modelRows,predictions,{withContext});
    variants.push({mode,withContext,predictions,scores});
    console.log(JSON.stringify({withContext,total:scores.total,valid:scores.valid,citationExact:scores.citationExact,
      correctAbstentions:scores.correctAbstentions,strictInvalidOnRefusal:scores.malformedOnAbstainCase,
      humanReviewRequired:scores.humanReviewRequired}));
  }
} finally {
  if (model) await model.dispose();
  await llama.dispose();
}
await writeFile(output,JSON.stringify({modelSpec,runtime:"node-llama-cpp CPU",
  catalogVersion:data.version,notice:"Offline inference only; not sealed blind evaluation", retrieval, variants},null,2)+"\n",{flag:"wx"});
