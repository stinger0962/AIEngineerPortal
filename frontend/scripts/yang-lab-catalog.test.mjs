import assert from "node:assert/strict";
import {test} from "node:test";
import {createChapterLookup,lookupChapter} from "../src/app/toolkits/yang/chapter-lookup.ts";
import {labComparisonPreset,readingLabAdditions,readingLabCatalogVersion} from "../src/app/toolkits/yang/lab/catalog.ts";
import {catalogEntries,catalogVersion} from "../src/app/toolkits/yang/passages.ts";
import {readExpandedPilot} from "./yang-training/data.mjs";

test("every lab-only entry matches editorially verified material without altering existing catalogues",async()=>{
  const data=await readExpandedPilot("e3");
  const selections=createChapterLookup([...catalogEntries,...readingLabAdditions],readingLabCatalogVersion);
  assert.equal(catalogEntries.length,10);
  assert.equal(readingLabAdditions.length,10);
  assert.equal(new Set([...catalogEntries,...readingLabAdditions].map(r=>r.title)).size,10);
  for (const entry of readingLabAdditions) {
    const prior=data.repository.get(entry.id.slice(4));
    if (entry.id.startsWith("lab-shanju-")) {
      assert.equal(prior,undefined);
      assert.equal(entry.holding?.shelfmark,"308 07365");
      assert.equal(new URL(entry.holding.url).origin,"https://rbook.ncl.edu.tw");
      assert.equal(entry.title,"山居四要");
      assert.equal(entry.chapter,"序");
      assert.equal(entry.edition,"中医笈成；元至正二十年（1360）徐仁文寫刊本");
      assert.equal(new URL(entry.url).origin,"https://jicheng.tw");
    } else {
      assert.ok(prior);
      for (const key of ["title","chapter","edition","excerpt","url"]) assert.equal(entry[key],prior[key]);
      assert.equal(prior.rights,"public-domain-edition-cc0");
    }
    assert.equal(lookupChapter(entry.id).status,"not_available");
    assert.equal(selections(entry.id,catalogVersion).status,"stale_catalog");
    const selected=selections(entry.id,readingLabCatalogVersion);
    assert.equal(selected.status,"found");
    assert.equal(selected.href,entry.url+"#:~:text="+encodeURIComponent(entry.excerpt));
  }
  assert.throws(()=>createChapterLookup([readingLabAdditions[0],readingLabAdditions[0]],readingLabCatalogVersion),/Duplicate/);
});

test("guided comparison accepts only the reviewed route key and points to two excerpts of one book",()=>{
  const preset=labComparisonPreset("shanju");
  assert.ok(preset);
  const rows=[preset.first,preset.second].map(id=>readingLabAdditions.find(row=>row.id===id));
  assert.equal(rows[0].title,"山居四要");
  assert.equal(rows[0].title,rows[1].title);
  assert.notEqual(rows[0].id,rows[1].id);
  for(const invalid of [undefined,"SHANJU",["shanju","shanju"],"lab-shanju-preface-001","个人问题 shanju"])
    assert.equal(labComparisonPreset(invalid),undefined);
});
