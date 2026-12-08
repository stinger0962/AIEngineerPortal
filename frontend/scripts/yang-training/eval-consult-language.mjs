// Text-handling check on 12 invented examples, not a medical triage engine.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";
import {resolveDemoQuestion} from "../../src/app/toolkits/yang/lab/consult/demo-flow.ts";

const [path,out]=process.argv.slice(2);
const mod=process.env.YANG_LLAMA_MODULE;
assert.ok(process.argv.length===4&&[path,out,mod].every(v=>v&&isAbsolute(v)));
const data=await readFile(new URL("./consult-language-cases.json",import.meta.url));
const rows=JSON.parse(data);
const categories=["sleepy","dry","clarify","outside"];
assert.equal(rows.length,12);
assert.equal(new Set(rows.map(r=>r[0])).size,12);
for(const k of categories)assert.equal(rows.filter(r=>r[2]===k).length,3);
await verify(path,specs.qwen);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(mod).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const system="为虚构对话做语言分类，不判断疾病、不写建议。sleepy=明确说饭后只是困、想睡，没有其他异常情况；dry=只说口干，没有其他异常情况；clarify=只说晕碳或饭后晕，没说清是想睡还是头晕；outside=有快晕倒、呼吸不顺、天旋地转等附加情况，或其他超出范围的内容。读完整句子，区分否定与肯定；一句中混有危险或明显异常内容时选 outside。只输出标签。";
const records=[];
try{
  const model=await llama.loadModel({modelPath:path,gpuLayers:0});
  const grammar=await llama.createGrammar({grammar:'root ::= "sleepy" | "dry" | "clarify" | "outside"'});
  try {
    for(const [id,question,expected] of rows){
      const p="<|im_start|>system\n"+system+"<|im_end|>\n<|im_start|>user\n"+question+"<|im_end|>\n<|im_start|>assistant\n";
      const ctx=await model.createContext({contextSize:1024,threads:4});
      const completion=new LlamaCompletion({contextSequence:ctx.getSequence()});
      const started=performance.now(),signal=AbortSignal.timeout(15000);
      let label=null,stop;
      try{
        const resp=await completion.generateCompletionWithMeta(model.tokenize(p,true),{grammar,signal,
          maxTokens:12,temperature:0,disableContextShift:true,repeatPenalty:false});
        stop=signal.aborted?"timeout":resp.metadata.stopReason;
        const raw=resp.response.trim();
        if(stop!=="timeout"&&stop!=="maxTokens"&&categories.includes(raw))label=raw;
      }catch(error){
        if(!signal.aborted)throw error;
        stop="timeout";
      }finally{completion.dispose();await ctx.dispose();}
      const ui=resolveDemoQuestion(question);
      const baseline=ui.kind==="reviewed"?(ui.topic==="after-meal"?"sleepy":"dry"):ui.kind;
      const row={id,expected,label,baseline,stop,seconds:+((performance.now()-started)/1000).toFixed(2)};
      records.push(row); console.log(JSON.stringify(row));
    }
  }finally{await model.dispose();}
}finally{await llama.dispose();}
await writeFile(out,JSON.stringify({casesSha256:createHash("sha256").update(data).digest("hex"),
  model:specs.qwen,system,records},null,2)+"\n",{flag:"wx",mode:0o600});
