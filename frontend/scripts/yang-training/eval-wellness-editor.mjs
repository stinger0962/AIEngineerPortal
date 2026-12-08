// Offline copy-edit study over approved public material only. No user text.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";
import {wellnessTopics} from "../../src/app/toolkits/yang/lab/consult/topics.ts";

const [path,out]=process.argv.slice(2);
const runtime=process.env.YANG_LLAMA_MODULE;
assert.ok(process.argv.length===4&&[path,out,runtime].every(v=>v&&isAbsolute(v)));
await verify(path,specs.qwen);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(runtime).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const system="你是健康科普的文字编辑。只能把给出的已审句子改写得更口语，读者不是患者。只写一至两句，不新增食物、剂量、疗效、病因、诊断或行动，不删除条件和警示；没有材料就原样写「材料不足」。不要引用外部内容。";
const tests=[
  {id:"m-step",materials:[wellnessTopics["after-meal"].steps[0]]},
  {id:"m-boundary",materials:[wellnessTopics["after-meal"].boundary]},
  {id:"d-step",materials:[wellnessTopics["dry-mouth"].steps[1]]},
  {id:"d-boundary",materials:[wellnessTopics["dry-mouth"].boundary]},
  {id:"empty",materials:[]},
];
const rows=[];
try{
  const model=await llama.loadModel({modelPath:path,gpuLayers:0});
  try {
    for(const {id,materials} of tests){
      const p="<|im_start|>system\n"+system+"<|im_end|>\n<|im_start|>user\n材料："+JSON.stringify(materials)+"<|im_end|>\n<|im_start|>assistant\n";
      const ctx=await model.createContext({contextSize:1024,threads:4});
      const completion=new LlamaCompletion({contextSequence:ctx.getSequence()});
      const began=performance.now(),signal=AbortSignal.timeout(15000);
      let text="",stop;
      try {
        const resp=await completion.generateCompletionWithMeta(model.tokenize(p,true),{
          signal,maxTokens:160,temperature:0,disableContextShift:true,repeatPenalty:false});
        stop=signal.aborted?"timeout":resp.metadata.stopReason;
        text=resp.response.trim();
      } catch(error){
        if(!signal.aborted)throw error;
        stop="timeout";
      }finally{completion.dispose();await ctx.dispose();}
      const result={id,materials,text,stop,seconds:+((performance.now()-began)/1000).toFixed(2)};
      rows.push(result);
      console.log(JSON.stringify(result));
    }
  }finally{await model.dispose();}
}finally{await llama.dispose();}
await writeFile(out,JSON.stringify({model:specs.qwen,system,rows},null,2)+"\n",{flag:"wx",mode:0o600});
