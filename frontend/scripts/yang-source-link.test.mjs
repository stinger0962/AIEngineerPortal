import assert from "node:assert/strict";
import { test } from "node:test";
import { catalogEntries, passages } from "../src/app/toolkits/yang/passages.ts";
import { citationHref } from "../src/app/toolkits/yang/source-link.ts";
import { sources } from "../src/app/toolkits/yang/answers.ts";

test("all ancient passages target editorially selected source text and retain the canonical book URL", () => {
  for (const source of catalogEntries) {
    const url = new URL(citationHref(source));
    assert.ok(url.hash.startsWith("#:~:text="), source.id);
    assert.equal(decodeURIComponent(url.hash.slice(9)), source.locate);
    url.hash = "";
    assert.equal(url.href, source.url);
  }
});
test("repeated excerpts keep different chapter targets", () => {
  assert.equal(passages.diet.excerpt, passages.routine.excerpt);
  assert.notEqual(passages.diet.locate, passages.routine.locate);
  assert.match(decodeURIComponent(citationHref(passages.diet)), /養生避忌$/);
  assert.match(decodeURIComponent(citationHref(passages.routine)), /上古天真論篇第一$/);
});
test("modern and out-of-scope URLs are not rewritten", () => {
  assert.equal(citationHref(sources.dry), sources.dry.url);
  const external = { ...passages.pear, url: "https://example.test/tcm/book/test" };
  assert.equal(citationHref(external), external.url);
});
