import assert from "node:assert/strict";
import { test } from "node:test";
import { catalogEntries, catalogVersion, passages } from "../src/app/toolkits/yang/passages.ts";
import { lookupChapter } from "../src/app/toolkits/yang/chapter-lookup.ts";

test("every visible catalogue ID resolves to the exact reviewed edition and locator", () => {
  assert.equal(new Set(catalogEntries.map(({ id }) => id)).size, catalogEntries.length);
  for (const entry of catalogEntries) {
    const result = lookupChapter(entry.id, catalogVersion);
    assert.equal(result.status, "found");
    assert.equal(result.entry, entry);
    assert.ok(result.href.startsWith(entry.url + "#:~:text="));
  }
});

test("identical quotations stay tied to the selected edition and chapter", () => {
  const a = lookupChapter(passages.diet.id);
  const b = lookupChapter(passages.routine.id);
  assert.equal(a.entry.excerpt, b.entry.excerpt);
  assert.notEqual(a.entry.edition, b.entry.edition);
  assert.notEqual(a.href, b.href);
});

test("no guessing from invalid, missing, unsupported, or health-related text", () => {
  assert.deepEqual(lookupChapter(""), { status: "not_selected" });
  for (const input of [null, undefined, {}, [passages.diet.id], "__proto__", "食飲有節",
    "我口干，饮膳正要怎么说", passages.diet.id + " ", "not-in-the-catalog"]) {
    assert.deepEqual(lookupChapter(input), { status: "not_available" });
  }
});

test("stale selection never silently retargets an otherwise valid ID", () => {
  assert.deepEqual(lookupChapter(passages.diet.id, "old"), { status: "stale_catalog" });
});
