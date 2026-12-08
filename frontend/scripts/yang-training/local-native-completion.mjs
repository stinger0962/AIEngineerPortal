import {spawn} from "node:child_process";
import {isAbsolute} from "node:path";

// The only argument is the pinned, verified model's file path. The prompt is
// streamed on stdin; stdout carries only a short constrained class label.
export function nativeCompletion(executable,model,prompt){
  if (!isAbsolute(executable)||!isAbsolute(model)||Buffer.byteLength(prompt)>2500) return Promise.resolve(null);
  return new Promise(resolve=>{
    const proc=spawn(executable,[model],{stdio:["pipe","pipe","ignore"],shell:false,
      signal:AbortSignal.timeout(18_000),env:{LANG:"C",OMP_NUM_THREADS:"2"}});
    let text="";
    proc.stdin.on("error",()=>{});
    proc.stdout.on("data",chunk=>{
      text+=chunk.toString("utf8");
      if(text.length>48)proc.kill();
    });
    proc.on("error",()=>resolve(null));
    proc.on("close",code=>resolve(code===0&&text.length<=48?text.trim():null));
    proc.stdin.end(prompt);
  });
}
