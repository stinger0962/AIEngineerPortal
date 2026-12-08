// No A/B, response grammar, external requests, or answer key in prompts.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";

const [base,domain,out]=process.argv.slice(2);
const modulePath=process.env.YANG_LLAMA_MODULE;
assert.ok(process.argv.length===5&&[base,domain,out,modulePath].every(x=>x&&isAbsolute(x)));
const buf=await readFile(new URL("./written-bibliography-cases.json",import.meta.url));
const suite=JSON.parse(buf);
assert.deepEqual(suite.questions.map(x=>x.id),["w1","w2","w3","w4","w5","w6"]);
assert.ok(suite.questions.every(x=>Object.keys(x).sort().join() === "id,question"));
for(const [name,path] of Object.entries({qwen:base,shennong:domain}))await verify(path,specs[name]);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(modulePath).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const system="只根據所附的古籍書目片段，用中文直接回答。必要時糾正問題裡的錯誤前提。可核實和不可核實的部分分開寫，不要猜。用 [P1] 等標明依據；不要引用其他來源。";
const settings={threads:4,contextSize:1024,maxTokens:128,timeoutMs:25_000,temperature:0};
const result={};
try{
  for (const [name,path] of Object.entries({qwen:base,shennong:domain})){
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
await writeFile(out,JSON.stringify({suite:suite.suite,caseSha256:createHash("sha256").update(buf).digest("hex"),
  specs,system,settings,result},null,2)+"\n",{flag:"wx",mode:0o600});
