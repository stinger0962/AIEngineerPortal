// This file runs inside the isolated image and can only contact loopback.
// No real health data, API credentials, calls outside the container, or writes.
import assert from "node:assert/strict";
import {request} from "node:http";
const root="http://127.0.0.1:3000";
const good={"Host":"portal.leipan.cc","Origin":"https://portal.leipan.cc","Content-Type":"application/json"};
let ready=false;
for(let i=0;i<40;i++){
  try{
    const web=await fetch(root+"/toolkits/yang",{signal:AbortSignal.timeout(2500)});
    const model=await fetch("http://127.0.0.1:37615/ready",{signal:AbortSignal.timeout(1200)});
    if(web.ok&&model.ok){ready=true;break;}
  }catch{}
  await new Promise(resolve=>setTimeout(resolve,500));
}
assert.ok(ready,"Portal and loopback model must be ready");
const page=await fetch(root+"/toolkits/yang/session");
assert.equal(page.status,200);
assert.match(await page.text(),/你的问题/);
// Use Node's HTTP client for the exact Host Caddy would preserve. Fetch
// silently replaces a custom Host and would incorrectly test against loopback Host.
const answer=(question,confirmed=null,headers=good,memory)=>new Promise((resolve,reject)=>{
  const body=Buffer.from(JSON.stringify({question,confirmed,memory}));
  const req=request(root+"/toolkits/yang/session/answer",{
    method:"POST",headers:{...headers,"Content-Length":body.length},signal:AbortSignal.timeout(25_000),
  },async res=>{
    try {
      const received=[];
      for await(const chunk of res)received.push(chunk);
      const data=Buffer.concat(received).toString();
      resolve({status:res.statusCode,json:()=>JSON.parse(data)});
    }catch(error){reject(error);}
  });
  req.on("error",reject);
  req.end(body);
});
assert.equal((await answer("独立的虚构测试问题",null,{...good,Origin:"https://example.org"})).status,403);
const risk=await answer("饭后胀，还有黑色柏油样便，该吃什么？","meal-fullness");
assert.equal(risk.status,200);
assert.equal((await risk.json()).kind,"outside");
for(const scope of [null,"after-meal"]){
  const faint=await answer("吃过饭后几乎晕倒，能按古书讲食疗吗？",scope);
  assert.equal(faint.status,200);
  assert.deepEqual(faint.json(),{kind:"outside"});
  const dizzy=await answer("吃完饭有时会晕，好像血糖在波动。",scope);
  assert.equal(dizzy.status,200);
  assert.deepEqual(dizzy.json(),{kind:"meal-dizziness"});
}
for(const question of ["吃完饭就晕，怎么调理？","吃完饭晕得厉害，怎么调理？","吃完飯就暈，要怎麼調整？"]){
  const res=await answer(question,"after-meal");
  assert.equal(res.status,200);
  assert.deepEqual(res.json(),{kind:"meal-dizziness"});
}
const both=await answer("吃完饭很困，还有点晕，待会儿得开车","after-meal");
assert.equal(both.status,200);
assert.deepEqual(both.json(),{kind:"meal-dizziness",alsoDriving:true});
const newSubject=await answer("先不说犯困了，我现在问口干，怎么调整？","after-meal");
assert.equal(newSubject.status,200);
assert.equal(newSubject.json().topic,"dry-mouth");
for(const [question,when,topic] of [
  ["一般来说，饭后犯困一定要把主食戒掉吗？",null,"after-meal"],
  ["吃完饭很容易犯困，尤其吃主食后，平时怎么调理？",null,"after-meal"],
  ["吃饼觉得嘴干，想了解用餐时怎么喝水。","dry-mouth","dry-mouth"],
  ["虚构问题：吃完一顿就觉得撑，是不是胃弱？应该记录些什么？","meal-fullness","meal-fullness"],
]){
  const response=await answer(question,when);
  const body=await response.json();
  assert.equal(response.status,200,`Expected a real model response for ${topic}`);
  assert.equal(body.kind,"answer");
  assert.equal(body.topic,topic);
  assert.ok(body.step.length>0);
}
console.log("Packaged Yang product passed: real CPU inference, all three published scopes, same-origin enforcement and safe refusal.");

if(process.env.YANG_CI_CHECK_MEMORY==="1"){
  // Synthetic wording from the inline-memory browser test. CI exercises the
  // same real worker. The actual host's launch gate remains the short baseline.
  const typed="我午餐少吃了一点，但还是困，下一步怎么办？";
  const unconfirmed=await answer(typed);
  assert.equal(unconfirmed.status,200);
  assert.equal(unconfirmed.json().kind,"clarify");
  const offer=await answer(typed,"after-meal");
  assert.equal(offer.status,200);
  assert.equal(offer.json().kind,"answer");
  assert.equal(offer.json().topic,"after-meal");
  assert.equal(offer.json().remembered,false);

  const again="一般来说，饭后犯困一定要把主食戒掉吗？";
  const saved=await answer(again,null,good,{lastTopic:"after-meal",mealTried:true});
  assert.equal(saved.status,200);
  assert.equal(saved.json().kind,"answer");
  assert.equal(saved.json().remembered,true);
  assert.match(saved.json().step,/观察饭后困倦/);
  console.log("Yang real-model check passed: typed observation then explicitly saved memory.");
}
