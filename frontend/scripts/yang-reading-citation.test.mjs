import assert from "node:assert/strict";
import test from "node:test";
import {readingCitation} from "../src/app/toolkits/yang/reading-citation.ts";
import {readingLabAdditions,readingLabCatalogVersion} from "../src/app/toolkits/yang/lab/catalog.ts";

test("citation is copied with the original characters and only its scoped catalogue facts",()=>{
  const row=readingLabAdditions.find(r=>r.id==="lab-exp-bsxj-preface-003");
  const lines=readingCitation(row,readingLabCatalogVersion).split("\n");
  assert.deepEqual(lines.slice(0,4),[
    "原文：「正德丙寅春王正月古南沙鐵峰居士序」","书名：《保生心鉴》","篇章：序",
    "底本：中医笈成；《新刻保生心鑑》，清經鉏堂藍格鈔本（平圖011819）"]);
  assert.match(decodeURIComponent(lines[4]),/原文出处：https:\/\/jicheng\.tw.*#:~:text=正德丙寅春王正月古南沙鐵峰居士序/u);
  assert.equal(lines[5],`目录版本：${readingLabCatalogVersion}`);
  assert.equal(lines.length,6);
  assert.doesNotMatch(lines.join("\n"),/1506|公历|症状/u);
});
