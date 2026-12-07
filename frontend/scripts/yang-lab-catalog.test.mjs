import assert from "node:assert/strict";
import {test} from "node:test";
import {createChapterLookup,lookupChapter} from "../src/app/toolkits/yang/chapter-lookup.ts";
import {readingLabAdditions,readingLabCatalogVersion} from "../src/app/toolkits/yang/lab/catalog.ts";
import {catalogEntries,catalogVersion} from "../src/app/toolkits/yang/passages.ts";
import {readExpandedPilot} from "./yang-training/data.mjs";

test("every lab-only entry matches editorially verified material without altering existing catalogues",async()=>{
  const data=await readExpandedPilot("e3");
  const selections=createChapterLookup([...catalogEntries,...readingLabAdditions],readingLabCatalogVersion);
  assert.equal(catalogEntries.length,10);
  assert.equal(readingLabAdditions.length,8);
  assert.equal(new Set([...catalogEntries,...readingLabAdditions].map(r=>r.title)).size,9);
  for (const entry of readingLabAdditions) {
    const prior=data.repository.get(entry.id.slice(4));
    assert.ok(prior);
    for (const key of ["title","chapter","edition","excerpt","url"])
      assert.equal(entry[key],prior[key]);
    assert.equal(prior.rights,"public-domain-edition-cc0");
    assert.equal(lookupChapter(entry.id).status,"not_available");
    assert.equal(selections(entry.id,catalogVersion).status,"stale_catalog");
    const selected=selections(entry.id,readingLabCatalogVersion);
    assert.equal(selected.status,"found");
    assert.equal(selected.href,entry.url+"#:~:text="+encodeURIComponent(entry.excerpt));
  }
  assert.throws(()=>createChapterLookup([readingLabAdditions[0],readingLabAdditions[0]],readingLabCatalogVersion),/Duplicate/);
});
