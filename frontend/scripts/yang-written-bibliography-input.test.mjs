import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import test from "node:test";
import {writtenBibliographyInput} from "./yang-training/written-bibliography-input.mjs";

const data=JSON.parse(await readFile(new URL("./yang-training/holding-pair-cases.json",import.meta.url)));
test("the independent library record is the sole added evidence in each pair",()=>{
  const rows=Object.fromEntries(data.questions.map(row=>[row.id,row]));
  for(const id of ["h1","h2"]){
    const text=writtenBibliographyInput(data,rows[id+"-text"]);
    const withRecord=writtenBibliographyInput(data,rows[id+"-record"]);
    assert.doesNotMatch(text,/H1|07365|1360.*四卷|2冊/u);
    const onlyRecord="\n[H1] "+data.passages.find(x=>x.id==="H1").text;
    assert.ok(withRecord.includes(onlyRecord));
    assert.equal(withRecord.replace(onlyRecord,""),text);
    assert.doesNotMatch(withRecord,/includeHolding|h1-record|h2-record/u);
  }
  assert.equal(writtenBibliographyInput(data,{...rows["h1-text"],includeHolding:"true"}),
    writtenBibliographyInput(data,rows["h1-text"]));
});
