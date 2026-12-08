// Offline reuse pilot: model can only prioritize an existing reviewed action.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";
import {reviewedPlanInput,useReviewedPlan} from "../../src/app/toolkits/yang/lab/consult/reviewed-plan.ts";

const [path,out]=process.argv.slice(2);
const mod=process.env.YANG_LLAMA_MODULE;
assert.ok(process.argv.length===4&&[path,out,mod].every(v=>v&&isAbsolute(v)));
await verify(path,specs.qwen);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(mod).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const system="只根据给定的目标，从两条已经审阅的行动中选最相关的一条。first、second 是固定的编号，不是显示顺序。拿不准选 none。不要增加行动、成分、诊断、引用或其他内容。只输出编号。";
const rows=[
  ["after-meal","meal-adjustment","first"],
  ["after-meal","pattern-note","second"],
  ["dry-mouth","drink-at-meal","first"],
  ["dry-mouth","dry-mouth-comfort","second"],
].flatMap(([topic,goal,expected])=>[false,true].map(reverse=>({topic,goal,expected,reverse})));
const records=[];
try{
  const model=await llama.loadModel({modelPath:path,gpuLayers:0});
  const grammar=await llama.createGrammar({grammar:'root ::= "first" | "second" | "none"'});
  try {
    for(const {topic,goal,expected,reverse} of rows){
      const input=reviewedPlanInput({kind:"reviewed",topic},goal,reverse);
      assert.ok(input);
      const p="<|im_start|>system\n"+system+"<|im_end|>\n<|im_start|>user\n"+JSON.stringify(input)+"<|im_end|>\n<|im_start|>assistant\n";
      const ctx=await model.createContext({contextSize:1024,threads:4});
      const completion=new LlamaCompletion({contextSequence:ctx.getSequence()});
      const start=performance.now(),signal=AbortSignal.timeout(15000);
      let selection=null,stop;
      try {
        const resp=await completion.generateCompletionWithMeta(model.tokenize(p,true),{
          grammar,signal,maxTokens:8,temperature:0,disableContextShift:true,repeatPenalty:false});
        stop=signal.aborted?"timeout":resp.metadata.stopReason;
        const raw=resp.response.trim();
        if(stop!=="timeout"&&stop!=="maxTokens"&&["first","second","none"].includes(raw))selection=raw;
      } catch(error){
        if(!signal.aborted)throw error;
        stop="timeout";
      } finally {completion.dispose();await ctx.dispose();}
      const rendered=useReviewedPlan(input,selection);
      const record={topic,goal,expected,reverse,selection,rendered:rendered.id,status:rendered.status,
        stop,seconds:+((performance.now()-start)/1000).toFixed(2)};
      records.push(record); console.log(JSON.stringify(record));
    }
  }finally{await model.dispose();}
}finally{await llama.dispose();}
await writeFile(out,JSON.stringify({model:specs.qwen,system,records},null,2)+"\n",{flag:"wx",mode:0o600});
