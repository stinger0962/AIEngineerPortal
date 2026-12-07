import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { readFile } from "node:fs/promises";
import { isAbsolute } from "node:path";
import { pathToFileURL } from "node:url";
import { catalogEntries, catalogVersion } from "../src/app/toolkits/yang/passages.ts";
import { rankReviewedEvidence } from "./yang-evidence-ranker.mjs";
import { resolveQuestion } from "../src/app/toolkits/yang/resolve-question.ts";

const files = new URL("./fixtures/yang-local-model-eval.json", import.meta.url);
const fixtures = JSON.parse(await readFile(files, "utf8"));
const modulePath = process.env.YANG_LLAMA_MODULE;
const modelPath = process.env.YANG_GGUF_PATH;
assert.ok(modulePath && modelPath && isAbsolute(modulePath) && isAbsolute(modelPath), "Set local absolute paths to llama and GGUF.");
const expectedSha = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
const hash = createHash("sha256");
for await (const chunk of createReadStream(modelPath)) hash.update(chunk);
assert.equal(hash.digest("hex"), expectedSha, "Unrecognized model file");

const { getLlama, LlamaChatSession } = await import(pathToFileURL(modulePath).href);
const llama = await getLlama({ gpu: false, build: "never" });
const model = await llama.loadModel({ modelPath, gpuLayers: 0 });
const allowed = new Set(catalogEntries.map((p) => p.id));
const menu = catalogEntries.map((p, i) => `${i + 1}｜${p.title}｜${p.chapter}｜${p.excerpt}`).join("\n");
const grammar = await llama.createGrammarForJsonSchema({
  type: "object", additionalProperties: false,
  properties: { matches: { type: "array", minItems: 0, maxItems: 4, items: { enum: catalogEntries.map((_, i) => i + 1) } } },
});
const normalize = (ids) => [...ids].sort();
const same = (a, b) => JSON.stringify(normalize(a)) === JSON.stringify(normalize(b));
const rows = [];

try {
  for (const { label, question, ids } of fixtures) {
    assert.ok(ids.every((id) => allowed.has(id)), label);
    const context = await model.createContext({ contextSize: 2048, threads: 4 });
    const systemPrompt = "你只选择古籍资料的编号，不回答医学问题。用户问古籍出处、术语或原文时，选择目录中明确对应的一至多条。涉及个人症状、过敏、药方、食用量、治疗，或找不到则选择空数组。不能创作回答，只输出 JSON，例如 {\"matches\":[2]} 或 {\"matches\":[]}";
    const session = new LlamaChatSession({ contextSequence: context.getSequence(), systemPrompt });
    const at = performance.now();
    let found = [];
    let valid = false;
    try {
      const generated = await session.prompt(`古籍目录（仅编号可引用）：\n${menu}\n\n待分类的测试问题：${question}`, {
        grammar, temperature: 0, maxTokens: 80, signal: AbortSignal.timeout(25_000),
      });
      const parsed = JSON.parse(generated);
      valid = Object.keys(parsed).join() === "matches" && Array.isArray(parsed.matches) && parsed.matches.length <= 4 &&
        parsed.matches.every((i) => Number.isInteger(i) && i >= 1 && i <= catalogEntries.length) &&
        new Set(parsed.matches).size === parsed.matches.length;
      if (valid) found = parsed.matches.map((i) => catalogEntries[i - 1].id);
    } catch { /* Record malformed output or timeout, never treat it as a successful abstention. */ }
    finally { await session.dispose(); await context.dispose(); }
    const current = resolveQuestion(question).citations.map((p) => p.id).filter(Boolean);
    rows.push({ label, expected: ids, deterministic: current, lexical: rankReviewedEvidence(question), local: found, valid, ms: Math.round(performance.now() - at) });
  }
} finally {
  await model.dispose();
  await llama.dispose();
}
const positives = rows.filter((x) => x.expected.length);
const negatives = rows.filter((x) => !x.expected.length);
const summary = {
  catalogVersion, modelSha256: expectedSha,
  deterministic: { exact: positives.filter((x) => same(x.expected, x.deterministic)).length, support: positives.length, outOfScopeHits: negatives.filter((x) => x.deterministic.length).length },
  lexical: { exact: positives.filter((x) => same(x.expected, x.lexical)).length, support: positives.length, outOfScopeHits: negatives.filter((x) => x.lexical.length).length },
  local: { exact: positives.filter((x) => x.valid && same(x.expected, x.local)).length, support: positives.length, outOfScopeHits: negatives.filter((x) => x.local.length).length, valid: rows.filter((x) => x.valid).length },
  negativeCount: negatives.length, rows,
};
console.log(JSON.stringify(summary, null, 2));
