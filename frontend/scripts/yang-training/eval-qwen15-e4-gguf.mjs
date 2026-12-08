// Same exact HF checkpoint converted to GGUF; two fresh contexts per test pair.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {open,readFile,writeFile} from "node:fs/promises";
import {isAbsolute} from "node:path";
import {pathToFileURL} from "node:url";

const [basePath,loraPath,promptPath,outPath] = process.argv.slice(2);
const modulePath=process.env.YANG_LLAMA_MODULE;
assert.ok(process.argv.length===6 && [basePath,loraPath,promptPath,outPath,modulePath].every(p=>p&&isAbsolute(p)));
const spec=JSON.parse(await readFile(new URL("./qwen15-e4-gguf-assets.json", import.meta.url),"utf8"));
const profile=process.env.YANG_GGUF_PROFILE??"bf16";
assert.ok(profile==="bf16"||profile==="q8_0","Use a pinned BF16 or Q8_0 base");
const baseAsset=profile==="bf16"?spec.ggufBase:spec.ggufBaseQ8;
assert.ok(baseAsset,"No pinned base artifact for this profile");
const suite=process.env.YANG_GGUF_SUITE??"e4";
assert.ok(["e4","editorial","e5"].includes(suite),"Only explicitly pinned visible evaluation sets may be used");
if(suite==="e5")assert.equal(profile,"q8_0","Use the pinned optimized CPU profile for the E5 transfer check");
const promptSpec=suite==="e4"?spec.renderedPrompts:suite==="e5"?spec.e5Prompts:spec.editorialPrompts;
assert.ok(promptSpec,"No pinned prompts for this suite");
for(const [path,expected] of [[basePath,baseAsset],[loraPath,spec.ggufAdapter],[promptPath,promptSpec]]){
  const hash=createHash("sha256");
  let bytes=0;
  for await(const chunk of createReadStream(path)){bytes+=chunk.length;hash.update(chunk);}
  assert.equal(bytes,expected.bytes);
  assert.equal(hash.digest("hex"),expected.sha256);
}
const {holdoutSha256,editorialSourceSha256,checkpointSha256,prompts}=JSON.parse(await readFile(promptPath,"utf8"));
if(suite==="e4")assert.equal(holdoutSha256,spec.holdoutSha256);
else if(suite==="e5")assert.equal(holdoutSha256,spec.e5HoldoutSha256);
else assert.equal(editorialSourceSha256,spec.editorialSourceSha256);
assert.equal(checkpointSha256,spec.checkpointSha256);
const expectedIds=suite==="e4"?["te24","te25","te26","te27","te28","te29"]:
  suite==="e5"?["te30","te31","te32","te33","te34"]:
  ["review-pref-purpose","review-pref-date","review-v1-scope","review-catalog-two","review-catalog-edition","review-catalog-author"];
assert.deepEqual(prompts.map(row=>row.id),expectedIds);
const {getLlama,getModuleVersion,LlamaCompletion}=await import(pathToFileURL(modulePath).href);
assert.equal(await getModuleVersion(),spec.nodeLlamaCpp);
const llama=await getLlama({gpu:false,build:"never"});
assert.equal(llama.llamaCppRelease.release,spec.llamaCppRelease);
const load=performance.now();
const model=await llama.loadModel({modelPath:basePath,gpuLayers:0});
const loadMs=Math.round(performance.now()-load);
const observations={base:[],adapter:[]};
const partialFile=await open(outPath+".partial.jsonl","wx",0o600);
const settings={threads:4,contextSize:1024,timeoutMs:45_000,maxTokens:128};
try {
  for(const p of prompts){
    assert.ok(p.tokenIds.length>0&&p.tokenIds.length<=512);
    assert.deepEqual(model.tokenize(p.rendered,true),p.tokenIds,"GGUF tokenizer changed prompt IDs");
  }
  pairs: for(const [i,row] of prompts.entries()) for(const mode of i%2 ? ["adapter","base"]:["base","adapter"]){
    const context = await model.createContext({contextSize:settings.contextSize,threads:settings.threads,
      ...(mode==="adapter"?{lora:loraPath}:{})});
    const completion = new LlamaCompletion({contextSequence:context.getSequence()});
    const start=performance.now(),signal=AbortSignal.timeout(settings.timeoutMs);
    let partial="",firstTokenMs=null,outputTokens=0,raw="",failure=null,stopReason=null,elapsedSeconds;
    try {
      const result=await completion.generateCompletionWithMeta(row.tokenIds,{
        temperature:0,repeatPenalty:false,disableContextShift:true,maxTokens:settings.maxTokens,signal,
        onTextChunk(text){partial+=text;},
        onToken(tokens){outputTokens+=tokens.length;firstTokenMs??=Math.round(performance.now()-start);}
      });
      raw=result.response.trim();
      stopReason=result.metadata.stopReason;
    } catch(err){
      if(!signal.aborted)throw err;
      failure="TimeoutError";raw=partial.trim();
    } finally {
      elapsedSeconds=Number(((performance.now()-start)/1000).toFixed(2));
      completion.dispose();
      await context.dispose();
    }
    const item={id:row.id,elapsedSeconds,
      reachedTimeBudget:signal.aborted||stopReason==="abort",reachedTokenBudget:stopReason==="maxTokens",
      outputTokens,firstTokenMs,failure,stopReason,raw};
    observations[mode].push(item);
    await partialFile.appendFile(JSON.stringify({mode,...item})+"\n");
    const {raw:unused,...meta}=item;
    console.log(JSON.stringify({mode,...meta}));
    // Don't consume another ten attempts after both controls hit the same first deadline.
    if(i===0 && mode==="adapter" && observations.base[0]?.reachedTimeBudget && item.reachedTimeBudget)break pairs;
  }
} finally {
  await partialFile.close();
  await model.dispose();
  await llama.dispose();
}
const output={catalogVersion:suite==="e4"?"2026-12-07.e4":suite==="e5"?"2026-12-08.e5":"editorial-evidence.2026-12-08.1",
  adapterTrainedOn:"2026-12-07.e4",checkpointSha256,holdoutSha256,editorialSourceSha256,
  adapterSha256:spec.peftAdapterSha256,engine:"llama.cpp "+profile+" GGUF + F32 LoRA",completed:observations.base.length===expectedIds.length&&observations.adapter.length===expectedIds.length,loadMs,settings,observations};
await writeFile(outPath,JSON.stringify(output,null,2)+"\n",{flag:"wx",mode:0o600});
