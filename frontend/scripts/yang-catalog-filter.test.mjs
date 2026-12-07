import assert from "node:assert/strict";
import {test} from "node:test";
import {filterCatalogueLabels} from "../src/app/toolkits/yang/catalog-filter.ts";
import {readingLabAdditions} from "../src/app/toolkits/yang/lab/catalog.ts";
import {catalogEntries} from "../src/app/toolkits/yang/passages.ts";

const entries=[...catalogEntries,...readingLabAdditions];
test("metadata filtering handles curated traditional labels, book plus chapter, and explicit scope",()=>{
  assert.equal(filterCatalogueLabels(entries,"《保生心鑑》 序").length,3);
  assert.equal(filterCatalogueLabels(entries,"  ").length,18);
  assert.deepEqual(filterCatalogueLabels(entries,"本草擇要綱目 凡例").map(e=>e.id),["lab-exp-bcz-rules-001"]);
  assert.deepEqual(filterCatalogueLabels(entries.filter(e=>e.title==="保生心鉴"),"凡例"),[]);
});
test("filter does not search excerpts or symptoms, and never broadens arbitrary text",()=>{
  assert.deepEqual(filterCatalogueLabels(entries,"計總三十二圖"),[]);
  assert.deepEqual(filterCatalogueLabels(entries,"我口干，保生心鑑怎么治"),[]);
  assert.deepEqual(filterCatalogueLabels(entries,"《》"),[]);
  assert.deepEqual(filterCatalogueLabels(entries,"保生心鉴"+"x".repeat(40)),[]);
  assert.deepEqual(filterCatalogueLabels(entries,{title:"保生心鉴"}),[]);
});
