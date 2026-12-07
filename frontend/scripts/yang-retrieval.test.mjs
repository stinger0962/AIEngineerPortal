import assert from "node:assert/strict";
import { test } from "node:test";
import { answerQuestion } from "../src/app/toolkits/yang/answers.ts";
import { catalogVersion, passages, retrievePassages } from "../src/app/toolkits/yang/passages.ts";

const fixtures = [
  ["《飲膳正要》", ["yszy-vol1-yangsheng-001"]],
  ["作息規律", ["yszy-vol1-yangsheng-001"]],
  [" 食饮有节。 ", ["yszy-vol1-yangsheng-001"]],
  ["食療本草 梨", ["slbc-pear-heading-001"]],
  ["梨條目", ["slbc-pear-heading-001"]],
  ["黃帝內經素問", ["sw-siqi-001"]],
  ["四氣調神大論", ["sw-siqi-001"]],
  ["四季养生", ["sw-siqi-001"]],
  ["春夏養陽，秋冬養陰", ["sw-siqi-001"]],
  ["古籍怎么说四季和作息", ["yszy-vol1-yangsheng-001", "sw-siqi-001"]],
  ["没有这本古籍", []],
  ["", []],
  ["食疗本草 我对梨过敏还能吃吗", []],
  ["口干且呼吸困难，查四季养生", []],
  ["饮食有节或给我开方", []],
  ["梨一天吃多少治疗口干", []],
  ["梨" + " ".repeat(161), []],
];
for (const [query, ids] of fixtures) {
  test(`retrieval: ${query.trim() || "(empty)"} / length ${query.length}`, () => {
    assert.deepEqual(retrievePassages(query).map((hit) => hit.id), ids);
  });
}
test("source IDs are unique, versioned and carry permission and edition metadata", () => {
  assert.match(catalogVersion, /^\d{4}-\d{2}-\d{2}\.\d+$/);
  const catalog = Object.values(passages);
  assert.equal(new Set(catalog.map((p) => p.id)).size, catalog.length);
  for (const p of catalog) {
    assert.equal(new URL(p.url).hostname, "jicheng.tw");
    assert.ok(p.edition && p.chapter && p.excerpt && p.rights);
  }
  assert.equal(passages.pear.excerpt, passages.pear.chapter);
  assert.equal(passages.pear.rights, "classical-heading-only");
  assert.ok(passages.seasonal.crossCheck);
});
test("curated answers and search use the same citation records", () => {
  assert.strictEqual(answerQuestion("对梨过敏能吃梨吗？").citations[0], retrievePassages("梨")[0]);
  assert.strictEqual(answerQuestion("古籍怎样看待日常饮食和作息？").citations[1], retrievePassages("四季养生")[0]);
  assert.equal(answerQuestion("四季养生"), null);
});
