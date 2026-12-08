import assert from "node:assert/strict";
import {test} from "node:test";
import {filterCatalogueLabels,filterCatalogueQuote} from "../src/app/toolkits/yang/catalog-filter.ts";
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

test("explicit quote search stays in one book and requires a contiguous literal match",()=>{
  const match=filterCatalogueQuote(entries,"保生心鉴"," 「計總三十二圖」 ");
  assert.equal(match.length,1);
  assert.equal(match[0].excerpt,"計總三十二圖");
  for(const [book,query] of [
    ["","計總三十二圖"],["随息居饮食谱","計總三十二圖"],["保生心鉴","計總圖"],
    ["保生心鉴","计总三十二图"],["保生心鉴","圖"],["保生心鉴","圖".repeat(41)],
    ["保生心鉴","我想找計總三十二圖来治口干"],["保生心鉴","「」"],
  ]) assert.deepEqual(filterCatalogueQuote(entries,book,query),[]);
});
