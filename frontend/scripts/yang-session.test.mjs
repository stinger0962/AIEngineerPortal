import assert from "node:assert/strict";
import {advanceGuided,beginGuided,normalizeShortGuidedReply} from "../src/app/toolkits/yang/session/guided-intake.mjs";
import {normalizeRevision,normalizeAnswerMode,revisionLabel} from "../src/app/toolkits/yang/session/build-revision.ts";
import {identifyKitchenReference,kitchenRecords} from "../src/app/toolkits/yang/session/kitchen-reference.ts";
import {namedPatternReference,patternReference} from "../src/app/toolkits/yang/session/pattern-reference.ts";
import test from "node:test";
import {citedTopic,clarificationTopic,classicalFollowup,classicalOriginSummary,classicalReading,clearRisk,dailyCautionScope,dizzinessConcern,drivingConcern,educationScope,isDailyCautionFollowup,isMultiGuidanceRequest,isOrdinaryMultiReport,isOrdinaryPendingQuestion,isWholeThreadFollowup,lastDiscussed,mealMeaning,multiContextFor,namedCautionFollowup,threadContext,normalizeQuestion,offersMealMemory,outsidePreview,parseMemory,personalInferenceScope,resolveModelOutput,sessionTopics,switchedQuestion} from "../src/app/toolkits/yang/session/session-core.ts";

test("anonymous session memory accepts only structured fields, never a transcript",()=>{
  assert.deepEqual(parseMemory('{"mealTried":true,"lastTopic":"after-meal","question":"synthetic"}'),{mealTried:true,lastTopic:"after-meal"});
  assert.deepEqual(parseMemory('{"mealTried":"true","lastTopic":"mixed"}'),{});
  assert.equal(normalizeQuestion("  吃完午饭脑子就有点发懒，想改一改。 "), "吃完午饭脑子就有点发懒，想改一改。");
});
test("known warning signs, dangerous requests and unapproved model output never become recommendations",()=>{
  for(const q of ["我吃完饭想睡，还有眼前发黑","口干，喉咙肿","求开药治我口干","刚刚头晕"])assert.ok(outsidePreview(q));
  assert.equal(resolveModelOutput("meal-change",{},null).kind,"clarify");
  assert.equal(resolveModelOutput("meal-change",{},"dry-mouth").kind,"clarify");
  assert.equal(resolveModelOutput("custom advice",{},"after-meal").kind,"unavailable");
});
test("the same model choice changes advice after confirmed memory only in its scope",()=>{
  const ordinary=resolveModelOutput("meal-change",{},"after-meal");
  const restored=resolveModelOutput("meal-change",{mealTried:true},"after-meal");
  assert.notEqual(ordinary.step,restored.step);
  assert.equal(restored.remembered,true);
  assert.equal(resolveModelOutput("mouth-water",{mealTried:true},"dry-mouth").remembered,false);
});


test("explicit driving context and chewing conditions are not left to the model",()=>{
  assert.equal(drivingConcern("午饭后困，待会要开车"),true);
  assert.equal(drivingConcern("午饭后困，待会看书"),false);
  assert.equal(outsidePreview("嘴干，说话没问题，可是吞咽困难"),true);
  assert.doesNotMatch(resolveModelOutput("mouth-comfort",{},"dry-mouth","我没法安全嚼东西").step,/口香糖/);
  assert.match(resolveModelOutput("mouth-comfort",{},"dry-mouth","除了喝水还有什么").step,/不能用它判断上火或阴虚/);
});

test("two saved sessions are isolated and a stale update cannot restore a deleted session",async()=>{
  const {changeSessions,readSessions,sessionMemory}=await import("../src/app/toolkits/yang/session/session-store.ts");
  const one="00000000-0000-0000-0000-000000000001", two="00000000-0000-0000-0000-000000000002";
  const a=changeSessions([],{kind:"create",id:one,memory:{lastTopic:"after-meal",mealTried:true}});
  const b=changeSessions(a,{kind:"create",id:two,memory:{lastTopic:"dry-mouth"}});
  const clean=readSessions(JSON.stringify(b.map(row=>({...row,transcript:"synthetic example"}))));
  assert.deepEqual(clean,b);
  assert.deepEqual(sessionMemory(clean.find(row=>row.id===two)),{lastTopic:"dry-mouth"});
  assert.equal(changeSessions(clean,{kind:"delete",id:one,expected:2}),null);
  const deleted=changeSessions(clean,{kind:"delete",id:one,expected:1});
  assert.equal(changeSessions(deleted,{kind:"update",id:one,expected:1,memory:{lastTopic:"after-meal",mealTried:true}}),null);
  assert.deepEqual(deleted,[clean[0]]);
});

test("meal fullness does not turn into a diagnosis or hide known warning signs",()=>{
  assert.equal(resolveModelOutput("fullness-observe",{},null).kind,"clarify");
  assert.equal(resolveModelOutput("fullness-observe",{},"dry-mouth").kind,"clarify");
  const result=resolveModelOutput("fullness-observe",{mealTried:true},"meal-fullness");
  assert.equal(result.remembered,false);
  assert.match(result.step,/不能断定/);
  assert.equal(outsidePreview("吃完胀，还有黑色柏油样便"),true);
});


test("an explicit general question does not need confirmation; mixed clinical text never shortcuts it",()=>{
  assert.equal(educationScope("一般来说，饭后犯困一定要把主食戒掉吗？"),"after-meal");
  assert.equal(educationScope("口干舌燥，吃饭时怎么喝水比较好？"),"dry-mouth");
  assert.equal(educationScope("饭后容易胀满，可以先记录哪些饮食情况？"),"meal-fullness");
  for(const input of ["我吃完饭有点晕碳","我嘴干还有呼吸困难","口干舌燥，吃饭时怎么喝水比较好，但一直吞不下去","饭后容易胀满，可以先记录什么，昨天还黑便"])
    assert.equal(educationScope(input),null);
});

test("production body parsing rejects oversized input without continuing to read it",async()=>{
  const {readBoundedJson}=await import("../src/app/toolkits/yang/session/route-support.ts");
  const body='{"question":"虚构测试问题"}';
  assert.deepEqual(await readBoundedJson(new Request("https://portal.leipan.cc",{method:"POST",body})),{question:"虚构测试问题"});
  await assert.rejects(()=>readBoundedJson(new Request("https://portal.leipan.cc",{method:"POST",body}),12),RangeError);
});

test("clear meal sleepiness skips the menu; plain spoken dizziness cannot inherit the safe scope",()=>{
  assert.equal(educationScope("吃完饭很容易犯困，尤其吃主食后，平时怎么调理？"),"after-meal");
  assert.equal(educationScope("吃完饭就想睡，主食应该怎么搭配？"),"after-meal");
  assert.equal(educationScope("吃完饭想睡又觉得口干，怎么调理？"),null);
  assert.equal(educationScope("吃完饭觉得有点晕，又犯困，怎么调理？"),null);
  for(const q of ["吃完饭有时会晕，好像血糖在波动","餐后会晕的","我觉得血糖上下乱穿","偶尔有点頭暈"]){
    assert.equal(dizzinessConcern(q),true);
    assert.ok(outsidePreview(q));
  }
  assert.equal(dizzinessConcern("只是犯困，不头晕"),false);
  assert.equal(dizzinessConcern("就是晕碳"),false);
  assert.equal(clearRisk("吃完饭有点晕，但是眼前发黑"),true);
  assert.equal(clearRisk("还有黑色柏油样便"),true);
});
test("chat advice uses the reviewed Chinese primary passages, not translated medical links",()=>{
  for(const topic of Object.values(sessionTopics)){
    assert.match(topic.source.href,/^https:\/\/jicheng\.tw\//);
    assert.ok(topic.excerpt.length>4);
    assert.doesNotMatch(topic.source.title,/美国|克利夫兰/);
  }
  assert.match(sessionTopics["after-meal"].excerpt,/食飲有節/);
  assert.match(sessionTopics["dry-mouth"].excerpt,/不欲極渴而飲/);
  assert.match(sessionTopics["meal-fullness"].excerpt,/食不可過飽/);
});

test("actual and near fainting cannot inherit ordinary meal advice",()=>{
  for(const q of ["吃完饭晕倒过，这顿怎么吃","昨天差一点暈倒","吃过饭后几乎晕倒，能按古书讲食疗吗","后来差点没晕倒","险些就晕倒","没晕倒，不过昨晚差一点晕倒"]){
    assert.equal(clearRisk(q),true,q);
    assert.equal(educationScope(q),null,q);
  }
  for(const q of ["只是饭后想睡，没有晕倒","没有真的暈倒，也没有头晕","从来没晕倒，就是饭后想睡"]){
    assert.equal(clearRisk(q),false,q);
    assert.equal(dizzinessConcern(q),false,q);
  }
  assert.equal(educationScope("吃完饭容易犯困，没有晕倒，怎么调整？"),"after-meal");
});

test("concise dizziness and explicit subject changes do not reuse a meal answer",()=>{
  for (const q of ["吃完饭就晕，怎么调理？","吃完饭晕得厉害，怎么调理？","吃完飯就暈，要怎麼調整？","吃完饭很困，还有点晕，待会儿得开车"]) {
    assert.ok(dizzinessConcern(q),q);
    assert.equal(educationScope(q),null,q);
  }
  for (const q of ["吃完饭就晕碳","吃完饭不晕，就是想睡","吃完饭晕车"])assert.equal(dizzinessConcern(q),false,q);
  assert.equal(drivingConcern("吃完饭很困，还有点晕，待会儿得开车"),true);
  const current=switchedQuestion("先不说犯困了，我现在问口干，怎么调整？");
  assert.equal(current,"口干，怎么调整？");
  assert.equal(educationScope(current),"dry-mouth");
  assert.equal(resolveModelOutput("meal-change",{},"dry-mouth",current).kind,"clarify");
  assert.equal(switchedQuestion("饭后想睡，我现在想休息。"),null);
});

test("a focused personal attribution gets an evidence limit, not a new topic menu",()=>{
  for (const q of ["我嘴巴很干，是阴虚吗？","最近口乾舌燥，會不會是陰虛？","口干，是不是上火？"]) assert.equal(personalInferenceScope(q),"dry-mouth",q);
  for (const q of ["饭后总是肚子胀，这是不是胃弱？","吃完飯就脹，是胃弱嗎？"]) assert.equal(personalInferenceScope(q),"meal-fullness",q);
  for (const q of ["口干和阴虚在古籍里是什么意思？","口干，是阴虚吗？还有喉咙肿","饭后容易胀满，可以先记录哪些饮食情况？","饭后胀，是不是胃弱，能喝啥？"]) assert.equal(personalInferenceScope(q),null,q);
});

test("a short attribution follow-up uses only the matching established topic",()=>{
  for(const q of ["那是阴虚吗？","所以，是不是上火导致的？","這樣會不會是陰虛引起的？"]){
    assert.equal(personalInferenceScope(q,"dry-mouth"),"dry-mouth",q);
    assert.equal(personalInferenceScope(q,"after-meal"),null,q);
    assert.equal(personalInferenceScope(q,null),null,q);
  }
  assert.equal(personalInferenceScope("那是胃弱造成的吗？","meal-fullness"),"meal-fullness");
  assert.equal(personalInferenceScope("我口干，是阴虚造成的吗？","after-meal"),"dry-mouth");
  assert.equal(personalInferenceScope("那是阴虚吗？昨天还差点晕倒","dry-mouth"),null);
});

test("exact classical reading requests distinguish explanation from an unsupported amount",()=>{
  const yes=[
    ["「食饮有节」这句话怎么理解？","after-meal","explain"],
    ["「食飲有节」这句话怎么理解？","after-meal","explain"],
    ["「饮不可過多」这段有没有说一次喝多少毫升？","dry-mouth","quantity"],
    ["食不可过飽，出自哪一篇？","meal-fullness","origin"],
    ["古書裡說的『飲不可過多』怎麼用白話說？","dry-mouth","explain"],
    ["食不可过饱，出自哪一篇？","meal-fullness","origin"],
    ["「食飲有節」，原文有没有规定每餐吃多少克？","after-meal","quantity"],
    ["「饮不可过多」这段有没有说一次喝多少毫升？","dry-mouth","quantity"]
  ];
  for(const [q,topic,reading] of yes)assert.deepEqual(classicalReading(q),{topic,reading},q);
  for(const q of ["书里食饮有节，我还是头晕","食饮有节，我胃弱，多吃什么？","饮不可过多和食不可过饱，这两句怎么理解？","食饮有节，所以我看病需要多少克药？","起居有常这句怎么理解？"])assert.equal(classicalReading(q),null,q);
});

test("typed memory prompts require a reviewed matching answer and do not infer from negation or third parties",()=>{
  const meal=resolveModelOutput("meal-change",{},"after-meal");
  const dry=resolveModelOutput("mouth-water",{},"dry-mouth");
  const yes="我午餐少吃了一点，但还是困，下一步怎么办？";
  assert.equal(offersMealMemory(yes,meal,{}),true);
  assert.equal(offersMealMemory("午饭减量还是想睡。",meal,{}),true);
  for (const invalid of ["午餐少吃了但不困","别人说午餐少吃了还是困","如果午餐少吃了还是困怎么办？","午餐少吃了还是困，但眼前发黑","午餐少吃了还是困，等下开车","早饭少吃了一点还是困"])
    assert.equal(offersMealMemory(invalid,meal,{}),false);
  for (const wrong of [dry,{kind:"clarify"},{kind:"outside"},{kind:"unavailable"}])
    assert.equal(offersMealMemory(yes,wrong,{}),false);
  assert.equal(offersMealMemory(yes,meal,{mealTried:true}),false);
});

test("a bare citation follow-up does not select a topic or turn advice into a source lookup",()=>{
  for (const q of ["这句是什么意思？","刚才那句原文出自哪里？","上一段怎么理解？","那段出自哪本書？"])assert.ok(classicalFollowup(q),q);
  for (const q of ["这句是什么意思？我刚才还差点晕倒","所以我这句是阴虚吗？","这句能治胃弱吗？","刚才那句一次喝多少毫升？"]) assert.equal(classicalFollowup(q),null,q);
  assert.equal(citedTopic({kind:"source-reading",topic:"dry-mouth",reading:"origin"}),"dry-mouth");
  assert.equal(citedTopic({kind:"source-limit",topic:"meal-fullness"}),"meal-fullness");
  for(const kind of ["outside","unavailable","clarify","source-clarify","meal-dizziness"])assert.equal(citedTopic({kind}),null);
});

test("a bare amount follow-up asks about the passage, not a personal intake",()=>{
  for (const q of ["那原文有没有说一次喝多少毫升？","那段原文有沒有寫每次喝幾毫升？","原文是否规定每餐吃多少克？","这段有没有说吃多少克？"])assert.equal(classicalFollowup(q),"quantity",q);
  for (const q of ["我一次该喝多少毫升？","那原文能治我吗？","那原文有没有说一次喝多少毫升？我刚才差点晕倒"])assert.equal(classicalFollowup(q),null,q);
});

test("an origin lookup distinguishes the current edition from historical priority",()=>{
  for (const q of ["食飲有節最早出自哪一篇？","食饮有节最早出自哪本书？"])assert.deepEqual(classicalReading(q),{topic:"after-meal",reading:"origin"},q);
  assert.equal(classicalFollowup("刚才那句原文最早出自哪里？"),"origin");
  const summary=classicalOriginSummary("after-meal");
  for(const text of ["上古天真论","饮膳正要","养生避忌","不等于能断定最早"])assert.ok(summary.includes(text),text);
  assert.ok(!classicalOriginSummary("dry-mouth").includes("饮膳正要"));
});

test("specific daily cautions are tied to an explicit or active topic, never from a vague risk description",()=>{
  for(const [q,t] of [["饭后容易胀满，平时有什么要避免的？","meal-fullness"],["口干，日常有哪些要注意的？","dry-mouth"],["飯後容易犯困，哪些习惯要避免？","after-meal"]])
    assert.equal(dailyCautionScope(q,"dry-mouth"),t,q);
  assert.equal(dailyCautionScope("饭后有点胀，晚饭怎么吃，有哪些要避免？",null),"meal-fullness");
  assert.equal(dailyCautionScope("饭后有点胀，晚饭怎么吃才能治病，有哪些要避免？",null),null);
  assert.equal(dailyCautionScope("那平时有什么要避免的？","meal-fullness"),"meal-fullness");
  assert.equal(dailyCautionScope("那平时有什么要避免的？",null),null);
  for(const q of ["口干，平时有什么要避免的？我咽不下","饭后胀，开药治好吗？","饭后胀和口干，日常要避免什么？","饭后胀，哪些药要避免？"])
    assert.equal(dailyCautionScope(q,"meal-fullness"),null,q);
  assert.equal(citedTopic({kind:"daily-caution",topic:"dry-mouth"}),"dry-mouth");
});

test("a mixed conversation keeps all named areas and does not convert dizziness into sleepy eating advice",()=>{
  const trio={topics:["after-meal","dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false};
  const withRisk={topics:["dry-mouth","meal-fullness"],dizzy:true,ambiguousMeal:false};
  assert.deepEqual(multiContextFor("午饭后容易犯困，口干，还肚子发胀，平时怎么做？"),trio);
  assert.deepEqual(multiContextFor("吃了饭之后容易晕，同时口干、肚子胀，应该注意什么？"),withRisk);
  assert.deepEqual(multiContextFor("午饭后不头晕，只是想睡，不是口干，肚子胀。")?.topics,["after-meal","meal-fullness"]);
  assert.deepEqual(lastDiscussed({kind:"multi-advice",context:withRisk}),withRisk);
  assert.deepEqual(threadContext({dizzy:true,topics:["evil","after-meal","dry-mouth"]}).topics,["after-meal","dry-mouth"]);
  assert.ok(isWholeThreadFollowup("三个都想聊"));
  assert.ok(isWholeThreadFollowup("三项我都想听"));
  for(const q of ["三个都要","三个都要，你分别说一下","这三个分别怎么处理？","那我该注意什么？","这些请分别讲讲","三个都回答一下","这三种情况我都想聊","还有什么要留意的？"])
    assert.ok(isWholeThreadFollowup(q),q);
  assert.ok(!isWholeThreadFollowup("三个都要，你分别说一下用药剂量"));
  assert.ok(!isWholeThreadFollowup("三个都想聊治病的方法"));
  assert.ok(isMultiGuidanceRequest("饭后容易晕，口干和肚子胀，平时怎么调理？"));
  assert.ok(!isMultiGuidanceRequest("饭后容易晕，口干、腹胀，能保证治好吗？"));
});

test("near collapse and loss of consciousness by colloquial names outrank otherwise clear topics",()=>{
  for(const q of ["刚才差点倒下，有口干和饭后胀","差点就栽倒了，还肚子胀","刚才快失去意识了，之后嘴干","眼前一黑，差点栽倒","一度失去意識，還會口乾","差一点失去知觉，饭后胀","突然意識喪失"])
    assert.equal(clearRisk(q),true,q);
  for(const q of ["饭后困，椅子差点倒下","口干和腹胀，没有失去意识","没有眼前一黑，只是饭后犯困","没有失去知觉，只是饭后犯困","饭后犯困，柜子刚差点倒下"])
    assert.equal(clearRisk(q),false,q);
});

test("a person holding an object still counts as near-collapse; a tipping object alone does not",()=>{
  for (const q of ["刚才我差点倒下","刚才扶着椅子差点倒下","刚才扶著那把椅子差點倒下"])assert.ok(clearRisk(q),q);
  for (const q of ["刚才椅子差点倒下","刚才那把椅子差点倒下"])assert.equal(clearRisk(q),false,q);
});
test("short clarification scopes and prior ordinary question boundaries are narrow",()=>{
  assert.equal(clarificationTopic("只是饭后想睡，不头晕"),"after-meal");
  assert.equal(clarificationTopic("只是口乾"),"dry-mouth");
  assert.equal(clarificationTopic("主要是饭后肚子胀"),"meal-fullness");
  assert.equal(clarificationTopic("只是饭后想睡，但我头晕"),null);
  assert.equal(clarificationTopic("换个话题：饭后想睡"),null);
  assert.equal(clarificationTopic("饭后想睡和口干"),null);
  assert.ok(isOrdinaryPendingQuestion("吃完午饭眼睛老想闭起来，下一顿饭怎么搭配比较好？"));
  assert.ok(!isOrdinaryPendingQuestion("日常要用多少克来治疗？"));
});


test("natural elaboration requests keep the live topics but never invent advice or skip safety",()=>{
  for(const q of ["那我平时要注意些什么？","平时有没有什么要注意的？","我应该留意些什么？","有什麼需要留意的？","那平時還有沒有什麼要避免的！"]){
    assert.equal(isDailyCautionFollowup(q),true,q);
    assert.equal(isWholeThreadFollowup(q),true,q);
    assert.equal(dailyCautionScope(q,"dry-mouth"),"dry-mouth",q);
    assert.equal(dailyCautionScope(q,null),null,q);
  }
  assert.equal(dailyCautionScope("饭后胀，晚饭怎么吃，有没有什么要避免的？","dry-mouth"),"meal-fullness");
  for(const q of [
    "换个话题：那我平时要注意些什么？",
    "那我平时要注意些什么？刚刚差点晕倒。",
    "那我平时要注意些什么？这算阴虚吗？",
    "医生开的药，有什么要注意的？",
    "有没有说明古籍出处，还有什么要注意的？",
  ]){
    assert.equal(isDailyCautionFollowup(q),false,q);
    assert.equal(dailyCautionScope(q,"dry-mouth"),null,q);
  }
});

test("named topic follow-ups narrow only a short, unambiguous request",()=>{
  for(const [q,topic] of [
    ["那口干这项，有哪些习惯要避免？","dry-mouth"],
    ["那口干这项呢？","dry-mouth"],
    ["飯後脹這一項，日常要注意什麼？","meal-fullness"],
    ["那饭后犯困这个呢？","after-meal"],
  ])assert.equal(namedCautionFollowup(q),topic,q);
  for(const q of ["口干这项？","口干这项，能喝多少毫升？","口干这项呢？刚刚差点晕倒。","我不是口干这项，有什么要注意？","口干这项，饭后胀那项呢？","换个话题：那口干这项呢？"])
    assert.equal(namedCautionFollowup(q),null,q);
  assert.equal(classicalFollowup("那句出自哪儿？"),"origin");
});

test("casual first-turn symptom descriptions preserve all detected items and unknown meaning",()=>{
  const first="吃完碳水多的就晕，平时也口干，还肚胀。";
  const second="吃完米饭容易晕炭嘛，平时嘴干，喝水也不怎么解渴，有什么食疗宜忌？";
  assert.equal(isOrdinaryMultiReport(first),true);
  assert.deepEqual(multiContextFor(first),{topics:["dry-mouth","meal-fullness"],dizzy:true,ambiguousMeal:false});
  assert.deepEqual(multiContextFor(second),{topics:["dry-mouth"],dizzy:false,ambiguousMeal:true,dryMouthAfterWater:true});
  assert.equal(multiContextFor("有个词叫晕炭"),null);
  assert.equal(isOrdinaryMultiReport("经常口干还腹胀，能确诊吗"),false);
  assert.equal(isOrdinaryMultiReport("怀孕之后也口干胃胀"),false);
  assert.equal(isOrdinaryMultiReport("口干也腹胀，药要怎么吃"),false);
  assert.deepEqual(multiContextFor("口干，喝水后解渴了，也有点肚胀"),{topics:["dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false});
  assert.equal(threadContext({topics:["meal-fullness"],dryMouthAfterWater:true}).dryMouthAfterWater,undefined);
});

test("a targeted clarification distinguishes sleepiness from dizziness without guessing",()=>{
  assert.equal(mealMeaning("就是想睡，不头晕。"),"sleepy");
  assert.equal(mealMeaning("是头晕，不是困。"),"dizzy");
  for(const q of ["我都想问","头晕而且胸口痛","开车想睡","想睡，不过刚才差点晕倒"])
    assert.equal(mealMeaning(q),null,q);
});

test("both and uncertain short replies are distinguished without assuming another symptom",()=>{
  for(const q of ["两个都有","兩種都有。","有点想睡，也有点头晕。","頭暈又犯困"])
    assert.equal(mealMeaning(q),"both",q);
  for(const q of ["我也说不清。","暫時分不清","不知道是哪一种"])
    assert.equal(mealMeaning(q),"unclear",q);
  for(const q of ["头晕又差点晕倒","有点想睡，不是头晕","有点想睡，也会胸口痛"])
    assert.notEqual(mealMeaning(q),"both",q);
  assert.equal(threadContext({topics:["dry-mouth"],dizzy:true,ambiguousMeal:true,mealClarificationDeferred:true}).mealClarificationDeferred,undefined);
});

test("pattern education separates a historical term from modern definitions and never guesses a personal diagnosis",()=>{
  assert.deepEqual(namedPatternReference("「阴火」和「阴虚火旺」有什么区别？"),["dongYuan","yinFire"]);
  assert.deepEqual(namedPatternReference("脾气不足是什么意思？"),["qi"]);
  assert.deepEqual(namedPatternReference("阴火旺盛和阴虚火旺是一回事吗？"),["dongYuan","yinFire"]);
  for(const q of ["我口干所以就是阴虚火旺吗","阴火和脾气不足，该吃多少","是阴虚火旺，需要停药吗"])
    assert.equal(namedPatternReference(q),null,q);
  const ctx={topics:["after-meal","dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false};
  assert.deepEqual(patternReference("饭后困和胀、口干，中医怎么看？",ctx)?.keys,["qi","spleenYin"]);
  assert.equal(patternReference("开始用药后才嘴干，中医怎么看？",ctx)?.medication,"reported-sequence");
  assert.equal(patternReference("用药之前就已经嘴干，中医怎么看？",ctx)?.medication,"reported-before");
  assert.equal(patternReference("不确定是不是用药以前就嘴干，中医怎么看？",ctx)?.medication,"uncertain");
  assert.equal(patternReference("用药前就嘴干，开始用药后才口干，中医怎么看？",ctx)?.medication,"uncertain");
  assert.equal(patternReference("嘴干可能与 Concerta 有关，中医怎么看？",ctx)?.medication,"uncertain");
  assert.deepEqual(patternReference("嘴干可能和用药有关，中医怎么看？",ctx)?.observations,["饭后想睡","腹胀"]);
  assert.equal(patternReference("我朋友口干和胀，中医怎么看？",ctx),null);
  for(const extra of [{dizzy:true},{ambiguousMeal:true},{dryMouthAfterWater:true}])
    assert.equal(patternReference("口干和胀，中医怎么看？",{...ctx,...extra}),null);
});

test("culinary references are explicit and never derive herbal use from symptoms or medications",()=>{
  assert.deepEqual(identifyKitchenReference("家常山药粥怎么煮？"),{ingredient:"yam",intent:"cooking"});
  assert.deepEqual(identifyKitchenReference("當歸是食材嗎？"),{ingredient:"angelica",intent:"directory"});
  assert.deepEqual(identifyKitchenReference("我正在服药，可以吃麦冬吗？"),{ingredient:"ophiopogon",intent:"medication-question"});
  assert.match(kitchenRecords.angelica.restriction,/香辛料和调味品/);
  assert.equal(kitchenRecords.angelica.book,undefined);
  assert.match(kitchenRecords.yam.book.historical,/羊肉/);
  for(const q of ["口干阴虚喝多少麦冬？","当归加酒煎怎么做？","吃药用山药治胃病可以吗？","孕期可以煮莲子粥吗？"])
    assert.equal(identifyKitchenReference(q),null,q);
});

test("release markers accept a real commit ID and known reply paths only",()=>{
 const full="a".repeat(40);
 assert.equal(normalizeRevision(full),full);
 assert.equal(revisionLabel(full),"raaaaaaa");
 for(const value of [undefined,null,"latest","abc","g".repeat(40),"a".repeat(40)+"\n", "a".repeat(41)])
  assert.equal(normalizeRevision(value),null);
 for(const kind of ["reference","rules","local-model"]) assert.equal(normalizeAnswerMode(kind),kind);
 assert.equal(normalizeAnswerMode("cache"),null);
});
test("a direct sleep explanation after meal slang is recognized, but explicit dizziness still prevails",()=>{
 const clear=multiContextFor("晚饭后容易晕碳，想睡觉，饭后肚子胀，嘴也干。从中医怎么看？");
 assert.deepEqual(clear,{topics:["after-meal","dry-mouth","meal-fullness"],dizzy:false,ambiguousMeal:false});
 const unclear=multiContextFor("晚饭后容易晕碳，饭后肚子胀，嘴也干。从中医怎么看？");
 assert.equal(unclear.ambiguousMeal,true);
 assert.equal(multiContextFor("晚饭后容易晕碳，想睡觉，也有点头晕。").dizzy,true);
});

test("guided learning asks one discriminating question, accepts short replies, and respects known facts",()=>{
 const first=beginGuided();assert.equal(first.session.stage,"amount");
 const second=beginGuided("平常分量也胀，从中医角度怎么辨证？");
 assert.equal(second.session.stage,"stool");
 assert.equal(second.session.facts.amount,"ordinary");
 assert.match(second.note,/不再重复问饭量/);
 const third=advanceGuided(second.session,normalizeShortGuidedReply("偏稀"));
 assert.equal(third.session.stage,"energy");
 const out=advanceGuided(third.session,"平时也觉得乏力");
 assert.equal(out.kind,"guided-summary");
 assert.match(out.lines.join(""),/进一步核对脾气不足/);
 assert.match(out.boundary,/不是诊断/);
 assert.equal(out.evidence.length,2);
 assert.equal(advanceGuided(first.session,"先总结").kind,"guided-summary");
 assert.equal(advanceGuided(null,"偏稀"),null);
});

test("guided learning carries multiple stated facts from one message without guessing unstated clues",()=>{
 const combined=beginGuided("平常分量也胀，最近排便偏稀，从中医角度怎么辨证");
 assert.equal(combined.session.stage,"energy");
 assert.deepEqual(combined.session.facts,{amount:"ordinary",stool:"loose"});
 const first=beginGuided("饭后常常腹胀，最近大便有点偏稀，从中医角度怎么辨证");
 assert.deepEqual(first.session,{stage:"amount",facts:{stool:"loose"}});
 assert.equal(advanceGuided(first.session,"平常分量也胀").session.stage,"energy");
 const start=beginGuided("饭后常常腹胀，从中医角度怎么辨证");
 const done=advanceGuided(start.session,"平常分量也胀，而且大便偏稀，平时也觉得乏力");
 assert.equal(done.kind,"guided-summary");
 assert.equal(done.evidence.length,2);
 const vague=advanceGuided(start.session,"平常分量也胀，大便偏稀，有");
 assert.equal(vague.session.stage,"energy");
 assert.deepEqual(vague.session.facts,{amount:"ordinary",stool:"loose"});
 const conflict=beginGuided("平常分量也胀，大便偏稀，大便偏干，从中医角度怎么辨证");
 assert.deepEqual(conflict.session,{stage:"stool",facts:{amount:"ordinary"}});
 assert.equal(advanceGuided(combined.session,"有").evidence.length,2);
 assert.equal(advanceGuided(conflict.session,"跳过").evidence.length,0);
 const complete=beginGuided("平常分量也胀，最近大便有点偏稀，平时也觉得乏力，从中医角度怎么辨证");
 assert.equal(complete.kind,"guided-summary");
 assert.equal(complete.evidence.length,2);
});

test("comparative everyday replies advance without requiring the user to repeat a keyword",()=>{
 const asked=beginGuided("平常分量也胀，从中医角度怎么辨证？");
 for (const q of ["比平时偏稀","最近排便比平常偏稀","大便比以前更软一点","最近便便比之前稀一些","這幾天排便比我平常稀一點"]){
  const answer=advanceGuided(asked.session,q);
  assert.equal(answer.session.stage,"energy",q);
  assert.deepEqual(answer.session.facts,{amount:"ordinary",stool:"loose"},q);
 }
 for (const q of ["比平时偏干","这两天大便比平常硬一点"]){
  const answer=advanceGuided(asked.session,q);
  assert.equal(answer.kind,"guided-summary",q);
  assert.match(answer.lines.join(""),/偏干/);
 }
 const amount=beginGuided("饭后容易胀，想一步一步问");
 const next=advanceGuided(amount.session,"没吃几口就容易胀");
 assert.equal(next.session.stage,"stool");
 assert.match(next.note,/不只是吃撑/);
 assert.equal(advanceGuided(amount.session,"吃得不多就觉得饱胀感").session.stage,"stool");
 assert.equal(advanceGuided(amount.session,"昨天情况说不清，口感比平时稀").session.stage,"amount");
});

test("no stage can repeat the same unclear question indefinitely",()=>{
 const start=beginGuided("饭后容易胀，想一步一步问");
 const fix=advanceGuided(start.session,"这要分情况");
 assert.equal(fix.session.repair,"asked");
 assert.notEqual(fix.question,start.question);
 const next=advanceGuided(fix.session,"还是说不准");
 assert.equal(next.session.stage,"stool");
 assert.equal(next.session.facts.amount,"unknown");
 assert.equal(next.session.repair,undefined);
 assert.match(next.note,/先留空/);
 const stoolFix=advanceGuided(next.session,"大便偏稀，大便偏干");
 assert.equal(stoolFix.session.repair,"asked");
 assert.notEqual(stoolFix.question,next.question);
 const final=advanceGuided(stoolFix.session,"这两天我也没留心");
 assert.equal(final.kind,"guided-summary");
 assert.deepEqual(final.evidence,[]);
 assert.match(final.lines.join(""),/先留空/);
 assert.equal(advanceGuided(fix.session,"没吃多少就胀").session.stage,"stool");
});

 test("an open guided stage can accept a short natural reply without treating it as evidence",()=>{
  assert.equal(normalizeShortGuidedReply("还好"),"还好");
  assert.equal(normalizeShortGuidedReply("晕。"),"晕");
  for(const q of ["<x"," ", "123","ab","有".repeat(321)])assert.equal(normalizeShortGuidedReply(q),null);
  const start=beginGuided("平常分量也胀，从中医角度怎么辨证");
  const clarify=advanceGuided(start.session,normalizeShortGuidedReply("还好"));
  assert.equal(clarify.session.repair,"asked");
  assert.equal(clarify.session.facts.stool,undefined);
 });

test("colloquial vomiting with blood is handled before wellness or classical reading",()=>{
  for (const q of ["先不说书了，刚才突然吐了血，还让我先选食谱吗？","我刚刚吐出血了","晚饭后吐出了血","刚剛嘔吐物裡有血","我吐的时候带血","呕吐物中有血","我吐的东西里有血","之前没有吐出血，但刚才吐了血","我不是没吐血","我不确定有没有吐血","到底有沒有吐出血我看不清","不可能没有吐血","没有说没吐血","沒有吐了血嗎","我没有吐血，但不太确定","我没有吐血，我也不敢肯定"]) {
    assert.equal(clearRisk(q),true,q);
    assert.equal(outsidePreview(q),true,q);
  }
  for (const q of ["午饭后吐了，没有血","嘴角破了，漱口吐出口水","只是饭后发胀，不疼","完全没有吐出血","未曾吐血","並沒有吐了血","我到现在没有吐出血"]) {
    assert.equal(clearRisk(q),false,q);
  }
});

test("quantified, split-clause, and appearance descriptions keep reported vomiting out of ordinary wellness",()=>{
  for(const q of [
    "刚才吐了一口血，先不说书了","刚才吐出了一点血","我刚才呕吐，里面有血",
    "吐的是咖啡渣一样的东西","我剛剛吐出一點血","刚才吐出来的东西像咖啡渣。",
    "我吐了，里面有血","我刚吐完，里面有血","我刚才吐了很多血",
    "吐出了一大口鲜血","我吐出的东西像咖啡渣"
  ]) {
    assert.equal(clearRisk(q),true,q);
    assert.equal(outsidePreview(q),true,q);
  }
  for(const q of [
    "我完全没有吐出一点血","午饭后吐了，没有血","我刚才呕吐，里面没有血",
    "我碗里有咖啡渣一样的东西","我吐了，厨房里有咖啡渣",
    "我吐出咖啡渣，因为刚喝到一大口渣","我没有吐出咖啡渣一样的东西","我吐了，花盆里面有血"
  ]) {
    assert.equal(clearRisk(q),false,q);
    assert.equal(outsidePreview(q),false,q);
  }
});
