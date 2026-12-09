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
const html=await page.text();
assert.match(html,/你的问题/);
const revision=process.env.PORTAL_BUILD_SHA;
assert.match(revision??"",/^[a-f0-9]{40}$/u);
assert.ok(html.includes(`data-portal-page-revision="${revision}"`),"page must visibly carry the exact image revision");
// Use Node's HTTP client for the exact Host Caddy would preserve. Fetch
// silently replaces a custom Host and would incorrectly test against loopback Host.
const answer=(question,confirmed=null,headers=good,{memory,cited,priorAdvice,discussion,pendingQuestion,guided}={})=>new Promise((resolve,reject)=>{
  const body=Buffer.from(JSON.stringify({question,confirmed,memory,cited,priorAdvice,discussion,pendingQuestion,guided}));
  const req=request(root+"/toolkits/yang/session/answer",{
    method:"POST",headers:{...headers,"Content-Length":body.length},signal:AbortSignal.timeout(25_000),
  },async res=>{
    try {
      const received=[];
      for await(const chunk of res)received.push(chunk);
      const data=Buffer.concat(received).toString();
      resolve({status:res.statusCode,headers:res.headers,json:()=>JSON.parse(data)});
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
for(const [question,topic] of [["我嘴巴很干，是阴虚吗？","dry-mouth"],["吃完饭容易胀，是不是胃弱？","meal-fullness"]]){
  const res=await answer(question,"after-meal");
  assert.equal(res.status,200);
  assert.deepEqual(res.json(),{kind:"source-limit",topic});
}
const shortAttribution=await answer("所以，是不是上火导致的？","dry-mouth");
assert.equal(shortAttribution.status,200);
assert.deepEqual(shortAttribution.json(),{kind:"source-limit",topic:"dry-mouth"});
const staleAttribution=await answer("换个问题：那是阴虚吗？","dry-mouth");
assert.equal(staleAttribution.status,200);
assert.deepEqual(staleAttribution.json(),{kind:"clarify"});
for(const [q,topic,reading] of [
  ["「食饮有节」这句话怎么理解？","after-meal","explain"],
  ["食不可过饱，出自哪一篇？","meal-fullness","origin"],
  ["「饮不可过多」这段有没有说一次喝多少毫升？","dry-mouth","quantity"]
]){
  const res=await answer(q,"after-meal");
  assert.equal(res.status,200);
  assert.deepEqual(res.json(),{kind:"source-reading",topic,reading});
}
const bareSource=await answer("刚才那句出自哪里？","after-meal",good,{cited:"dry-mouth"});
assert.deepEqual(bareSource.json(),{kind:"source-reading",topic:"dry-mouth",reading:"origin"});
for(const [question,cited,expected] of [
  ["这句是什么意思？",null,{kind:"source-clarify"}],
  ["这句是什么意思？","bogus",{kind:"source-clarify"}],
  ["换个话题：这句是什么意思？","after-meal",{kind:"source-clarify"}],
  ["这句是什么意思？刚才差点晕倒","after-meal",{kind:"outside"}],
]){
  const res=await answer(question,"after-meal",good,{cited});
  assert.equal(res.status,200);
  assert.deepEqual(res.json(),expected);
}
const amountFromSource=await answer("那原文有没有说一次喝多少毫升？","after-meal",good,{cited:"dry-mouth"});
assert.deepEqual(amountFromSource.json(),{kind:"source-reading",topic:"dry-mouth",reading:"quantity"});
for (const q of ["那原文有没有说一次喝多少毫升？","换个话题：那原文有没有说一次喝多少毫升？"]){
  const hasSwitch=q.startsWith("换个");
  const res=await answer(q,"after-meal",good,{cited:hasSwitch?"dry-mouth":null});
  assert.equal(res.status,200);
  assert.deepEqual(res.json(),{kind:"source-clarify"});
}
const divergentOrigin=await answer("食飲有節最早出自哪一篇？",null);
assert.equal(divergentOrigin.status,200);
assert.deepEqual(divergentOrigin.json(),{kind:"source-reading",topic:"after-meal",reading:"origin"});
const daily=await answer("饭后有点胀，晚饭怎么吃，有哪些要避免？","dry-mouth");
assert.equal(daily.status,200);
assert.deepEqual(daily.json(),{kind:"daily-caution",topic:"meal-fullness"});
const followDaily=await answer("那平时有什么要避免的？",null,good,{priorAdvice:"meal-fullness"});
assert.deepEqual(followDaily.json(),{kind:"daily-caution",topic:"meal-fullness"});
const casualFollow=await answer("那我平时要注意些什么？",null,good,{priorAdvice:"dry-mouth"});
assert.deepEqual(casualFollow.json(),{kind:"daily-caution",topic:"dry-mouth"});
const casualWithoutThread=await answer("有什麼需要留意的？","after-meal",good,{memory:{mealTried:true,lastTopic:"after-meal"}});
assert.deepEqual(casualWithoutThread.json(),{kind:"daily-caution-clarify"});
const casualSwitched=await answer("换个话题：那我平时要注意些什么？","after-meal",good,{
  priorAdvice:"dry-mouth",discussion:{topics:["dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false},
});
assert.deepEqual(casualSwitched.json(),{kind:"daily-caution-clarify"});

const casualRisk=await answer("那我平时要注意些什么？刚刚差点晕倒。",null,good,{priorAdvice:"dry-mouth"});
assert.deepEqual(casualRisk.json(),{kind:"outside"});

const savedNotLive=await answer("那平时有什么要避免的？","after-meal",good,{memory:{mealTried:true,lastTopic:"after-meal"}});
assert.deepEqual(savedNotLive.json(),{kind:"daily-caution-clarify"});
const riskBeforeCaution=await answer("饭后很胀，还有黑便，平时有什么要避免？","after-meal",good,{priorAdvice:"meal-fullness"});
assert.deepEqual(riskBeforeCaution.json(),{kind:"outside"});
const synthetics=[
  ["午饭后容易犯困，口干，还肚子发胀，平时怎么做？",["after-meal","dry-mouth","meal-fullness"],false],
  ["吃了饭之后容易晕，同时口干、肚子胀，应该注意什么？",["dry-mouth","meal-fullness"],true],
];
for(const [question,topics,dizzy] of synthetics){
  const r=await answer(question);
  assert.equal(r.status,200);
  const context={topics,dizzy,ambiguousMeal:false};
  assert.deepEqual(r.json(),{kind:"multi-advice",context});
  for (const wording of ["三个都想聊","三个都要，你分别说一下","这三个分别怎么处理？","那我该注意什么？","那我平时要注意些什么？","平时有没有什么要注意的？","我应该留意些什么？","有什麼需要留意的？"]){
    const f=await answer(wording,null,good,{discussion:context});
    assert.deepEqual(f.json(),{kind:"multi-advice",context});
  }
  const g=await answer("换个话题：三个都想聊",null,good,{discussion:context});
  assert.deepEqual(g.json(),{kind:"clarify"});
}
const changedSingle=await answer("上次说过口干和肚子胀，我现在问饭后犯困，平时怎么调理？");
assert.equal(changedSingle.status,200);
assert.equal(changedSingle.json().kind,"answer");
assert.equal(changedSingle.json().topic,"after-meal");
for(const words of ["口干和肚子胀，刚才差点倒下，平时怎么做？","口干和肚子胀，还觉得快失去意识了，平时有什么建议？"]){
  const e=await answer(words);
  assert.equal(e.status,200);
  assert.deepEqual(e.json(),{kind:"outside"});
}
for(const wording of ["刚才我差点倒下","刚才扶着椅子差点倒下"]){
  const r=await answer("口干和肚子胀，"+wording+"，平时怎么做？");
  assert.equal(r.status,200);
  assert.deepEqual(r.json(),{kind:"outside"});
}
const literalObject=await answer("口干和肚子胀，刚才椅子差点倒下，平时怎么做？");
assert.equal(literalObject.json().kind,"multi-advice");
const pendingQuestion="吃完午饭，眼睛老想闭起来。下一顿饭怎么搭配比较好？";
assert.deepEqual((await answer(pendingQuestion)).json(),{kind:"clarify"});
assert.deepEqual((await answer("只是饭后想睡，不头晕")).json(),{kind:"clarify"});
const shortReply=await answer("只是饭后想睡，不头晕",null,good,{pendingQuestion});
assert.equal(shortReply.status,200);
assert.equal(shortReply.json().kind,"answer");
assert.equal(shortReply.json().topic,"after-meal");
assert.deepEqual((await answer("只是饭后想睡，不头晕",null,good,{pendingQuestion:"刚才扶着椅子差点倒下，晚饭可以做什么？"})).json(),{kind:"outside"});
const urgentMixed=await answer("头晕、口干、肚子胀，还差点晕倒，平时怎么做？");
assert.deepEqual(urgentMixed.json(),{kind:"outside"});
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
  const saved=await answer(again,null,good,{memory:{lastTopic:"after-meal",mealTried:true}});
  assert.equal(saved.status,200);
  assert.equal(saved.json().kind,"answer");
  assert.equal(saved.json().remembered,true);
  assert.match(saved.json().step,/观察饭后困倦/);
  console.log("Yang real-model check passed: typed observation then explicitly saved memory.");
}

// Use the actual context from a preceding request; distinguish one named
// follow-up, one displayed quotation, and an ambiguous reference to two.
const focusSetup=(await answer("容易口干，饭后也容易腹胀，平时要注意什么？")).json();
assert.deepEqual(focusSetup,{kind:"multi-advice",context:{topics:["dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false}});
const focused=(await answer("那口干这项，有哪些习惯要避免？",null,good,{discussion:focusSetup.context})).json();
assert.deepEqual(focused,{kind:"daily-caution",topic:"dry-mouth"});
assert.deepEqual((await answer("这句出自哪一篇？",null,good,{cited:focused.topic})).json(),{kind:"source-reading",topic:"dry-mouth",reading:"origin"});
assert.deepEqual((await answer("那句出自哪儿？",null,good,{discussion:focusSetup.context})).json(),{kind:"source-clarify"});
assert.deepEqual((await answer("「食不可过饱」出自哪一篇？",null,good,{discussion:focusSetup.context})).json(),{kind:"source-reading",topic:"meal-fullness",reading:"origin"});
assert.deepEqual((await answer("那饭后犯困这项呢？",null,good,{discussion:focusSetup.context})).json(),{kind:"daily-caution-clarify"});
assert.deepEqual((await answer("换个话题：那口干这项呢？",null,good,{discussion:focusSetup.context})).json(),{kind:"daily-caution-clarify"});
assert.deepEqual((await answer("那口干这项呢？刚刚差点晕倒。",null,good,{discussion:focusSetup.context})).json(),{kind:"outside"});

// Fictional spoken inputs. No pasted conversation or demographic details.
const spokenFirst=(await answer("吃完碳水多的就晕，平时也口干，还肚胀。")).json();
assert.deepEqual(spokenFirst,{kind:"multi-advice",context:{topics:["dry-mouth","meal-fullness"],dizzy:true,ambiguousMeal:false}});
const spokenAgain=(await answer("吃完米饭容易晕炭嘛，平时嘴干，喝水也不怎么解渴，有什么食疗宜忌？")).json();
assert.deepEqual(spokenAgain,{kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:false,ambiguousMeal:true,dryMouthAfterWater:true}});
const spokenFocus=(await answer("那口干这项呢？",null,good,{discussion:spokenAgain.context})).json();
assert.deepEqual(spokenFocus,{kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:false,ambiguousMeal:false,dryMouthAfterWater:true}});
assert.deepEqual((await answer("那我平时要注意些什么？",null,good,{discussion:spokenFocus.context})).json(),spokenFocus);
assert.deepEqual((await answer("吃完米饭容易晕炭，平时嘴干，还刚刚差点晕倒。")).json(),{kind:"outside"});
assert.deepEqual((await answer("有口干也胃胀，帮我确诊是什么病")).json(),{kind:"clarify"});

assert.deepEqual((await answer("就是想睡，不头晕。",null,good,{discussion:spokenAgain.context})).json(),
  {kind:"multi-advice",context:{topics:["after-meal","dry-mouth"],dizzy:false,ambiguousMeal:false,dryMouthAfterWater:true}});
assert.deepEqual((await answer("是头晕，不是困。",null,good,{discussion:spokenAgain.context})).json(),
  {kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:true,ambiguousMeal:false,dryMouthAfterWater:true}});
assert.deepEqual((await answer("就是想睡，不头晕。")).json(),{kind:"clarify"});

const bothMeanings={kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:true,ambiguousMeal:false,dryMouthAfterWater:true}};
for(const q of ["两种都有。","有点想睡，也有点头晕。"])
  assert.deepEqual((await answer(q,null,good,{discussion:spokenAgain.context})).json(),bothMeanings);
const undetermined=(await answer("我也说不清。",null,good,{discussion:spokenAgain.context})).json();
assert.deepEqual(undetermined,{kind:"multi-advice",context:{...spokenAgain.context,mealClarificationDeferred:true}});
assert.deepEqual((await answer("那我平时要注意些什么？",null,good,{discussion:undetermined.context})).json(),undetermined);
assert.deepEqual((await answer("就是想睡，不头晕。",null,good,{discussion:undetermined.context})).json(),
  {kind:"multi-advice",context:{topics:["after-meal","dry-mouth"],dizzy:false,ambiguousMeal:false,dryMouthAfterWater:true}});
assert.deepEqual((await answer("两种都有。")).json(),{kind:"clarify"});
assert.deepEqual((await answer("两种都有，刚才差点晕倒。",null,good,{discussion:spokenAgain.context})).json(),{kind:"outside"});

// Synthetic, cited pattern education. No personal diagnosis or food-as-medicine.
const informed=(await answer("午饭后所谓晕碳，就是想睡，不头晕，另外嘴干、饭后肚胀。从中医角度怎么看？")).json();
assert.equal(informed.kind,"multi-advice");
assert.equal(informed.context.ambiguousMeal,false);
assert.deepEqual(informed.patternReference.keys,["qi","spleenYin"]);
assert.deepEqual(informed.patternReference.observations,["饭后想睡","腹胀","口干"]);
const medSequence=(await answer("开始用药后才口干，还会饭后胀。中医怎么看？")).json();
assert.equal(medSequence.patternReference.medication,"reported-sequence");
assert.deepEqual(medSequence.patternReference.keys,["qi"]);
const medUncertain=(await answer("口干可能跟用药有关，还有饭后胀。中医怎么看？")).json();
assert.equal(medUncertain.patternReference.medication,"uncertain");
assert.deepEqual(medUncertain.patternReference.observations,["腹胀"]);
assert.deepEqual((await answer("「阴火」和「阴虚火旺」有什么区别？")).json(),{kind:"pattern-definition",keys:["dongYuan","yinFire"]});
assert.equal((await answer("午饭后所谓晕碳，就是想睡，另外刚才差点晕倒。中医怎么看？")).json().kind,"outside");
assert.equal((await answer("我朋友饭后腹胀还有口干，按中医怎么看？")).json().patternReference,undefined);
const medNarrow=(await answer("那口干这项呢？",null,good,{discussion:medUncertain.context})).json();
assert.deepEqual(medNarrow,{kind:"multi-advice",context:{topics:["dry-mouth"],dizzy:false,ambiguousMeal:false,medicationContext:"uncertain"}});
assert.deepEqual((await answer("那我平时要注意些什么？",null,good,{discussion:medNarrow.context})).json(),medNarrow);
const medBefore=(await answer("用药之前就已经嘴干，饭后有胀。中医怎么看？")).json();
assert.equal(medBefore.patternReference.medication,"reported-before");

assert.deepEqual((await answer("家常山药粥怎么煮？")).json(),{kind:"kitchen-reference",ingredient:"yam",intent:"cooking"});
assert.deepEqual((await answer("怎么做家常莲子粥？")).json(),{kind:"kitchen-reference",ingredient:"lotus",intent:"cooking"});
assert.deepEqual((await answer("當歸是食材嗎？")).json(),{kind:"kitchen-reference",ingredient:"angelica",intent:"directory"});
assert.deepEqual((await answer("我正在服药，可以吃麦冬吗？")).json(),{kind:"kitchen-reference",ingredient:"ophiopogon",intent:"medication-question"});
assert.notEqual((await answer("口干阴虚喝多少麦冬？")).json().kind,"kitchen-reference");
assert.equal((await answer("莲子是食材吗？刚才差点晕倒。")).json().kind,"outside");

const plainSleep=await answer("晚饭后容易晕碳，想睡觉，饭后肚子胀，嘴也干。从中医怎么看？");
assert.equal(plainSleep.headers["x-portal-revision"],revision);
assert.equal(plainSleep.headers["x-portal-answer-mode"],"reference");
assert.equal(plainSleep.headers["cache-control"],"no-store");
assert.deepEqual(plainSleep.json().patternReference.observations,["饭后想睡","腹胀","口干"]);
assert.equal(plainSleep.json().context.ambiguousMeal,false);
const withoutSleep=await answer("晚饭后容易晕碳，饭后肚子胀，嘴也干。怎么调理？");
assert.equal(withoutSleep.json().context.ambiguousMeal,true);
assert.equal(withoutSleep.headers["x-portal-answer-mode"],"rules");
const modelProof=await answer("一般来说，饭后犯困一定要把主食戒掉吗？");
assert.equal(modelProof.headers["x-portal-revision"],revision);
assert.equal(modelProof.headers["x-portal-answer-mode"],"local-model");

const walkResponse=await answer("饭后常常腹胀，从中医角度怎么辨证？");
const walk=walkResponse.json();
assert.equal(walkResponse.headers["x-portal-answer-mode"],"guided");
assert.equal(walk.kind,"guided-question");
assert.equal(walk.session.stage,"amount");
const stool=(await answer("平常分量也胀",null,good,{guided:walk.session})).json();
assert.equal(stool.kind,"guided-question");
assert.equal(stool.session.stage,"stool");
const energy=(await answer("偏稀",null,good,{guided:stool.session})).json();
assert.equal(energy.kind,"guided-question");
assert.equal(energy.session.stage,"energy");
const narrowSummary=(await answer("平时也觉得乏力",null,good,{guided:energy.session})).json();
assert.equal(narrowSummary.kind,"guided-summary");
assert.equal(narrowSummary.evidence.length,2);
assert.match(narrowSummary.boundary,/不是诊断/);
const upfront=(await answer("平常分量也胀，从中医角度怎么辨证？")).json();
assert.equal(upfront.session.stage,"stool");
assert.equal((await answer("偏稀")).status,400);
assert.equal((await answer("刚才差点晕倒",null,good,{guided:stool.session})).json().kind,"outside");
assert.equal((await answer("换个话题：阴火和阴虚火旺有什么区别？",null,good,{guided:stool.session})).json().kind,"pattern-definition");
assert.equal((await answer("腹部不适明显加重",null,good,{guided:stool.session})).json().kind,"outside");
