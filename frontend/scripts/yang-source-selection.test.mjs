import assert from "node:assert/strict";
import {test} from "node:test";
import {inputForSourceSelection,scoreSourceSelection} from "./yang-training/selection-protocol.mjs";
const row={id:"test",question:"Test",context:[
  {id:"a",title:"test",chapter:"preface",excerpt:"text",url:"unsafe-for-prompt",edition:"metadata"},
  {id:"b",title:"test",chapter:"preface",excerpt:"text 2"}
],expected:{citations:["b"],answer:"REFERENCE_KEY"}};
test("selector sees excerpts but not the gold labels or raw URL",()=>{
  const input=inputForSourceSelection(row);
  assert.deepEqual(JSON.parse(input).passages.map(({id})=>id),["a","b"]);
  assert.ok(!input.includes("REFERENCE_KEY")&&!input.includes("unsafe-for-prompt"));
});
test("selector output is bounded, scoped, and must not offer prose",()=>{
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["b"]}'}).exact,true);
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["a"]}'}).exact,false);
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["c"]}'}).status,"outside_scope");
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["b","b"]}'}).status,"invalid");
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["b"],"answer":"do something"}'}).status,"invalid");
  assert.equal(scoreSourceSelection(row,{raw:'{"ids":["b"]}',failure:"TimeoutError"}).status,"timed_out");
  const unsupported={...row,expected:{citations:[]}};
  assert.equal(scoreSourceSelection(unsupported,{raw:'{"ids":["b"]}'}).selectedOnAbstainCase,true);
  assert.equal(scoreSourceSelection(unsupported,{raw:'{"ids":[]}'}).abstainSignal,true);
});
