// Qwen official 1.5B GGUF inference on reviewed synthetic cases. No local server,
// account, training, frozen G1 access, or product path.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {compilePilot, messagesFor,readExpandedPilot} from "./data.mjs";
import {scoreCases} from "./score.mjs";
import {auditEvidence} from "./evidence-audit.mjs";
import {inputForSourceSelection,scoreSourceSelection,sourceSelectionSchema} from "./selection-protocol.mjs";

const modelSpec={
  repository:"Qwen/Qwen2.5-1.5B-Instruct-GGUF",
  revision:"91cad51170dc346986eccefdc2dd33a9da36ead9",
  file:"qwen2.5-1.5b-instruct-q4_k_m.gguf",license:"Apache-2.0",
  bytes:1117320736,sha256:"6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
};
const [path,output,flag]=process.argv.slice(2);
const grammarTrial=flag==="--compare-selector-grammar";
const modulePath=process.env.YANG_LLAMA_MODULE;
assert.ok((process.argv.length===4||process.argv.length===5&&grammarTrial)&&[path,output,modulePath].every(x=>x&&isAbsolute(x)),"Use local absolute model and output paths, with YANG_LLAMA_MODULE. Optionally --compare-selector-grammar.");
let bytes=0;
const hash=createHash("sha256");
for await(const chunk of createReadStream(path)){bytes+=chunk.length;hash.update(chunk);}
assert.equal(bytes,modelSpec.bytes);
assert.equal(hash.digest("hex"),modelSpec.sha256);
const e3=await readExpandedPilot("e3");
const rows=compilePilot(e3.pilot,e3).test.filter(r=>["te18","te19","te20","te21","te22","te23"].includes(r.id));
assert.equal(rows.length,6);
const {getLlama,LlamaChatSession}=await import(pathToFileURL(modulePath).href);
const start=performance.now();
const llama=await getLlama({gpu:false,build:"never"});
const runtimeInitMs=Math.round(performance.now()-start);
let model;
const observations=[],settings={timeoutMs:25_000,contextSize:1536,threads:4,fullMaxTokens:128,selectorMaxTokens:48};
const selector="你只核对古籍原文。输出一个 JSON 对象，只有 ids 字段，值是足以回答问题的已提供编号数组。选最少且相关的编号。涉及个人诊断/治疗、把局部当全部、证据不够时输出 {\"ids\":[]}。不写解释，不写别的字段。";
let loadMs;
try {
  const load=performance.now();
  model=await llama.loadModel({modelPath:path,gpuLayers:0});
  loadMs=Math.round(performance.now()-load);
  const modes=grammarTrial?["selector","selector-grammar"]:["full","selector"];
  for(const [i,row] of rows.entries()) for(const mode of i%2?[...modes].reverse():modes){
    const grammar=mode==="selector-grammar"?await llama.createGrammarForJsonSchema(sourceSelectionSchema(row.context)):undefined;
    const [system,user] = messagesFor(row);
    const created=performance.now();
    const context=await model.createContext({contextSize:settings.contextSize,threads:settings.threads});
    const session=new LlamaChatSession({contextSequence:context.getSequence(),systemPrompt:mode==="full"?system.content:selector});
    const contextMs=Math.round(performance.now()-created);
    const started=performance.now();
    const p={id:row.id,mode,contextMs,firstTextMs:null,raw:"",failure:null};
    const signal=AbortSignal.timeout(settings.timeoutMs);
    let partial="";
    try {
      p.raw=await session.prompt(mode==="full"?user.content:inputForSourceSelection(row),{
        temperature:0,maxTokens:mode==="full"?settings.fullMaxTokens:settings.selectorMaxTokens,signal,grammar,
        onTextChunk(value){
          if(value && p.firstTextMs===null)p.firstTextMs=Math.round(performance.now()-started);
          partial+=value;
        },
      });
    } catch{
      p.raw=partial;
      p.failure=signal.aborted?"TimeoutError":"GenerationError";
    } finally {
      p.latencyMs=Math.round(performance.now()-started);
      await session.dispose();
      await context.dispose();
    }
    observations.push(p);
    const {raw,...meta}=p;
    console.log(JSON.stringify(meta));
  }
} finally {
  if(model)await model.dispose();
  await llama.dispose();
}
const full=observations.filter(p=>p.mode==="full");
const selections=rows.map(row=>scoreSourceSelection(row,observations.find(p=>p.mode==="selector"&&p.id===row.id)));
const score=grammarTrial ? {
  selector:selections,
  selectorGrammar:rows.map(row=>scoreSourceSelection(row,observations.find(p=>p.mode==="selector-grammar"&&p.id===row.id))),
} : {
  full:scoreCases(rows,full),
  evidence:rows.map(row=>({id:row.id,...auditEvidence(full.find(p=>p.id===row.id)?.raw,row.context)})),
  selector:selections,
};
await writeFile(output,JSON.stringify({modelSpec,catalogVersion:e3.version,settings,runtimeInitMs,loadMs,grammarTrial,score,observations},null,2)+"\n",{flag:"wx",mode:0o600});
