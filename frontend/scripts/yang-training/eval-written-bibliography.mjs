// No A/B, response grammar, external requests, or answer key in prompts.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";

const args=process.argv.slice(2);
const qwen4Only=args[0]==="--qwen4";
const [base,domain,out]=args;
const output=qwen4Only?args[2]:out;
const models=qwen4Only?{qwen4:args[1]}:{qwen:base,shennong:domain};
const modelSpecs={...specs,qwen4:{
  upstream:"Qwen/Qwen3-4B-Instruct-2507",
  repository:"unsloth/Qwen3-4B-Instruct-2507-GGUF",
  revision:"a06e946bb6b655725eafa393f4a9745d460374c9",
  file:"Qwen3-4B-Instruct-2507-Q4_K_M.gguf",bytes:2497281120,
  sha256:"3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
}};
const modulePath=process.env.YANG_LLAMA_MODULE;
assert.ok(args.length===3&&[...Object.values(models),output,modulePath].every(x=>x&&isAbsolute(x)));
const buf=await readFile(new URL("./written-bibliography-cases.json",import.meta.url));
const suite=JSON.parse(buf);
assert.deepEqual(suite.questions.map(x=>x.id),["w1","w2","w3","w4","w5","w6"]);
assert.equal(createHash("sha256").update(buf).digest("hex"),"17dd6f5a6141a89d03346cf0b8eaf739053c6229ffb925d8df1bfa6ddca0b7aa");
assert.ok(suite.questions.every(x=>Object.keys(x).sort().join() === "id,question"));
for(const [name,path] of Object.entries(models))await verify(path,modelSpecs[name]);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(modulePath).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const system="只根據所附的古籍書目片段，用中文直接回答。必要時糾正問題裡的錯誤前提。可核實和不可核實的部分分開寫，不要猜。用 [P1] 等標明依據；不要引用其他來源。";
const settings={threads:4,contextSize:1024,maxTokens:128,timeoutMs:25_000,temperature:0};
const result={};
try{
  for (const [name,path] of Object.entries(models)){
    const model=await llama.loadModel({modelPath:path,gpuLayers:0});
    result[name]=[];
    try {
      for(const row of suite.questions){
        const input= `材料：${suite.source.title}\n`+
          suite.passages.map(p=>`[${p.id}] ${p.text}`).join("\n")+ `\n問題：${row.question}`;
        const p="<|im_start|>system\n"+system+"<|im_end|>\n<|im_start|>user\n"+input+"<|im_end|>\n<|im_start|>assistant\n";
        const tokens=model.tokenize(p,true);
        assert.ok(tokens.length>0&&tokens.length<600);
        const ctx=await model.createContext({contextSize:settings.contextSize,threads:settings.threads});
        const completion=new LlamaCompletion({contextSequence:ctx.getSequence()});
        const start=performance.now(),signal=AbortSignal.timeout(settings.timeoutMs);
        let text="",stop;
        try{
          const response=await completion.generateCompletionWithMeta(tokens,{signal,maxTokens:settings.maxTokens,
            temperature:settings.temperature,disableContextShift:true,repeatPenalty:false});
          text=response.response.trim(); stop=signal.aborted?"timeout":response.metadata.stopReason;
        }catch(error){
          if(!signal.aborted)throw error;
          stop="timeout";
        } finally {completion.dispose();await ctx.dispose();}
        const obs={id:row.id,text,stop,seconds:+((performance.now()-start)/1000).toFixed(2)};
        result[name].push(obs);
        console.log(JSON.stringify({name,...obs}));
      }
    }finally{await model.dispose();}
  }
}finally{await llama.dispose();}
await writeFile(output,JSON.stringify({suite:suite.suite,caseSha256:createHash("sha256").update(buf).digest("hex"),
  specs:qwen4Only?{qwen4:modelSpecs.qwen4}:specs,system,settings,result},null,2)+"\n",{flag:"wx",mode:0o600});
