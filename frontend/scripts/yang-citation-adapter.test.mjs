import assert from "node:assert/strict";
import { test } from "node:test";
import { lookupCitations } from "../src/app/toolkits/yang/citation-adapter.ts";
import { catalogVersion, retrievePassages } from "../src/app/toolkits/yang/passages.ts";

const query = "古籍怎么说四季和作息";
const original = retrievePassages(query);
const ids = original.map(({ id }) => id);
const input = (newIds, version = catalogVersion) => JSON.stringify({ version, ids: newIds });

test("offline selector sees only public passages and emits a validated reordering", () => {
  const result = lookupCitations(query, (request) => {
    assert.deepEqual(Object.keys(request).sort(), ["candidates", "version"]);
    assert.equal(JSON.stringify(request).includes(query), false);
    for (const candidate of request.candidates) {
      assert.deepEqual(Object.keys(candidate).sort(), ["chapter", "excerpt", "id"]);
      assert.ok(Object.isFrozen(candidate));
    }
    return input(ids.toReversed());
  });
  assert.equal(result.status, "validated_order");
  assert.strictEqual(result.citations[0], original[1]);
  assert.strictEqual(result.citations[1], original[0]);
});

test("out-of-scope and medical requests never reach a selector", () => {
  let calls = 0;
  for (const question of ["对梨过敏能吃梨吗？", "口干是不是阴虚？", "用梨治病吃多少", "口干且呼吸困难，查四季养生"]) {
    const found = lookupCitations(question, () => { calls++; return input(ids); });
    assert.deepEqual(found, { status: "no_match", citations: [] });
  }
  assert.equal(calls, 0);
});

test("bad versions, invented IDs, unsolicited advice and broken responses keep trusted order", () => {
  const candidates = [
    () => input(ids, "old"),
    () => input([ids[0], "sw-tianzhen-001"]), // Real but not retrieved for this question.
    () => input([ids[0], "invented"]),
    () => input([ids[0], ids[0]]),
    () => input([ids[0]]),
    () => input([ids[0], ids[1], "extra"]),
    () => JSON.stringify({ version: catalogVersion, ids, advice: "model text" }),
    () => JSON.stringify({ version: catalogVersion, ids, url: "https://example.test" }),
    () => '{"version":',
    () => "x".repeat(2500),
    () => { throw new Error("offline failure"); },
  ];
  for (const choose of candidates) {
    const result = lookupCitations(query, choose);
    assert.equal(result.status, "fallback");
    assert.deepEqual(result.citations, original);
  }
  assert.equal(lookupCitations(query).status, "retrieved");
});
