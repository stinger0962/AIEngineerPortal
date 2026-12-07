import assert from "node:assert/strict";
import { test } from "node:test";
import { admissionErrors, checkPublishedCatalog, digest } from "./yang-admission.mjs";
import { catalogVersion, passages } from "../src/app/toolkits/yang/passages.ts";

test("published catalog matches reviewed edition, path, text and locator metadata", () => {
  assert.deepEqual(checkPublishedCatalog(), []);
});
test("unreviewed excerpts, edition swaps, and duplicate IDs are detected", () => {
  const p = passages.suiJing;
  const m = { version: catalogVersion, passages: { [p.id]: digest(p) } };
  assert.deepEqual(admissionErrors([p], m, catalogVersion), []);
  assert.match(admissionErrors([{ ...p, edition: "different edition" }], m, catalogVersion).join(" "), /changed excerpt/);
  assert.match(admissionErrors([{ ...p, excerpt: "new text" }], m, catalogVersion).join(" "), /changed excerpt/);
  assert.match(admissionErrors([{ ...p, id: "new-id-001" }], m, catalogVersion).join(" "), /missing matching review/);
  assert.match(admissionErrors([p, p], m, catalogVersion).join(" "), /duplicate ID/);
  assert.match(admissionErrors([], m, catalogVersion).join(" "), /missing from catalog/);
});
test("third-party URLs, unsupported rights and large content fail even with matching hash", () => {
  for (const patch of [{ url: "https://other.invalid/tcm/book/test" }, { rights: "unknown" }, { excerpt: "长".repeat(49) }]) {
    const p = { ...passages.pear, ...patch };
    const manifest = { version: catalogVersion, passages: { [p.id]: digest(p) } };
    assert.notEqual(admissionErrors([p], manifest, catalogVersion).length, 0);
  }
});
