// Offline editorial evaluation only. The product never calls or renders this output.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";
import {specs,verify} from "./eval-public-tcm-q4.mjs";
import {wellnessTopics} from "../../src/app/toolkits/yang/lab/consult/topics.ts";

const [modelPath,output]=process.argv.slice(2),modulePath=process.env.YANG_LLAMA_MODULE;
assert.ok([modelPath,output,modulePath].every(p=>p&&isAbsolute(p)));
const rows=JSON.parse(await readFile(new URL("./session-draft-cases.json",import.meta.url),"utf8"));
assert.equal(rows.length,6);
const editorialPrompt="你为养生应用写简短的中文答复草稿，只有编辑可以看到。只用已给依据，直接回答提问，提出一项适合该情景的行动。记忆是用户报告，不推断因果；没有效果就别重复同一建议。不要诊断、开药、给剂量、保证疗效或用其他资料。不要改写出处。驾驶或就医提醒若适用，要直接写清。只输出一至两句，不写标题。";
const hash=text=>createHash("sha256").update(text).digest("hex");
await verify(modelPath,specs.qwen);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(modulePath).href);
assert.equal(await getModuleVersion(),"3.22.4");
const llama=await getLlama({gpu:false,build:"never"});
const model=await llama.loadModel({modelPath,gpuLayers:0});
const records=[];
try {
  for(const row of rows){
    assert.equal(row.question.startsWith("虚构例："),true);
    const {steps,boundary}=wellnessTopics[row.topic];
    const memory=row.memory==="meal-volume-unchanged"?"曾小幅调整午餐量，那次困倦没有明显变化。":null;
    const payload=JSON.stringify({提问:row.question,会话记忆:memory,公开依据:steps,注意事项:boundary});
    const prompt="<|im_start|>system\n"+editorialPrompt+"<|im_end|>\n<|im_start|>user\n"+payload+"<|im_end|>\n<|im_start|>assistant\n";
    const ctx=await model.createContext({contextSize:1536,threads:4});
    const completion=new LlamaCompletion({contextSequence:ctx.getSequence()});
    const start=performance.now(),signal=AbortSignal.timeout(18_000);
    let answer="",stop;
    try{
      const result=await completion.generateCompletionWithMeta(model.tokenize(prompt,true),{
        signal,maxTokens:112,temperature:0,disableContextShift:true,repeatPenalty:false,
      });
      answer=result.response.trim();
      stop=signal.aborted?"timeout":result.metadata.stopReason;
    }catch(error){
      if(!signal.aborted)throw error;
      stop="timeout";
    }finally{completion.dispose();await ctx.dispose();}
    const entry={id:row.id,seconds:+((performance.now()-start)/1000).toFixed(2),stop,answer,promptHash:hash(prompt),answerHash:hash(answer)};
    console.log(JSON.stringify({id:entry.id,stop:entry.stop,seconds:entry.seconds}));
    records.push(entry);
  }
}finally{await model.dispose();await llama.dispose();}
await writeFile(output,JSON.stringify({model:specs.qwen,records},null,2)+"\n",{flag:"wx",mode:0o600});
