import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const base=new URL(process.argv[2]);
assert.equal(base.hostname,"127.0.0.1");
assert.ok(base.port&&base.protocol==="http:"&&!base.username&&!base.password&&!base.search&&!base.hash&&base.pathname==="/");
const {chromium,devices}=await import(pathToFileURL(process.env.PLAYWRIGHT_QA_MODULE));
const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_QA_CHROMIUM,args:["--no-sandbox"]});
try{
  const page=await browser.newPage(devices["Pixel 7"]);
  const payloads=[];
  const original="下一顿饭可以怎么搭配？";
  const intro="吃完饭容易犯困，平时怎么调理？";
  let recover;
  const waiting=new Promise(resolve=>{recover=resolve});
  await page.route("**/toolkits/yang/session/answer",async route=>{
    const body=route.request().postDataJSON();
    payloads.push(body);
    if(payloads.length===1)return route.fulfill({json:{kind:"answer",topic:"after-meal",step:"用于确定范围的合成回答",remembered:false}});
    if(payloads.length===2)return route.fulfill({status:503,json:{kind:"unavailable"}});
    await waiting;
    return route.fulfill({json:{kind:"answer",topic:"after-meal",step:"合成测试回答",remembered:false}});
  });
  await page.goto(new URL("/toolkits/yang/session",base).href);
  const field=page.getByRole("textbox",{name:"你的问题"});
  await field.fill(intro);
  await page.getByRole("button",{name:"发送",exact:true}).tap();
  await page.getByText("用于确定范围的合成回答",{exact:true}).waitFor();
  await field.fill(original);
  await page.getByRole("button",{name:"发送",exact:true}).tap();
  const retry=page.getByRole("button",{name:"重试这条问题",exact:true});
  await retry.waitFor();
  assert.equal(await page.getByRole("article").count(),2);
  await field.fill("我准备问另一条。");
  assert.equal(await retry.count(),0);
  await field.fill("");
  await retry.tap();
  await field.fill("这条新草稿不要清空。");
  recover();
  await page.getByText("合成测试回答",{exact:true}).waitFor();
  assert.equal(await field.inputValue(),"这条新草稿不要清空。");
  assert.equal(await page.getByRole("article").count(),2);
  assert.deepEqual(payloads.map(({question,confirmed})=>[question,confirmed]),[[intro,null],[original,"after-meal"],[original,"after-meal"]]);
  assert.equal(await page.evaluate(()=>localStorage.getItem("yang-local-sessions-v2")),null);
  console.log("Pixel 7: retry preserves exact scope, replaces one failed turn, keeps a new draft and stores nothing.");
  const guided="我饭后容易腹胀，想从中医角度一步一步问。";
  const amount="平常分量也胀";
  const loose="偏稀";
  const citation="这句原文是什么意思？";
  const failed="请先说说日常要注意什么？";
  const routePattern="**/toolkits/yang/session/answer";
  async function scenario(run,handler){
    const mobile=await browser.newPage(devices["Pixel 7"]);
    const requests=[];
    await mobile.route(routePattern,async route=>{
      const body=route.request().postDataJSON();
      requests.push(body);
      if(await handler?.(route,body,requests.length))return;
      await route.continue();
    });
    try{
      await mobile.goto(new URL("/toolkits/yang/session",base).href);
      const box=mobile.getByRole("textbox",{name:"你的问题"});
      const form=mobile.getByRole("button",{name:"发送",exact:true});
      const send=async message=>{await box.fill(message);await form.tap({timeout:5000});};
      const last=()=>mobile.getByRole("article").last();
      const unavailable=()=>last().getByRole("button",{name:"重试这条问题",exact:true}).waitFor();
      await run({mobile,requests,box,form,send,last,unavailable});
    } finally{await mobile.close();}
  }

  await scenario(async ({requests,send,last,unavailable})=>{
    await send(guided);
    await last().getByText(/平常分量吃完也容易胀/).waitFor();
    await send(amount);
    await last().getByText(/最近排便比你平常/).waitFor();
    await send(loose);
    await unavailable();
    // Natural continuation: a two-character reply must still be submittable.
    await send(loose);
    await last().getByText(/你平常也容易乏力吗/).waitFor();
    assert.equal(requests.at(-1).guided.stage,"stool");
    assert.deepEqual(requests.at(-1).guided,requests.at(-2).guided);
    // A valid safety response, unlike an outage, clears the guided state.
    await send("我快晕倒了，该吃什么？");
    await last().getByText(/超出演示范围/).waitFor();
    await send(citation);
    await last().getByText(/没有能对应的上一条引文/).waitFor();
    assert.equal(requests.at(-1).guided,undefined);
    assert.equal(requests.at(-1).cited,null);
  },async (route,_body,index)=>{
    if(index!==3)return false;
    await route.fulfill({status:503,json:{kind:"unavailable"}});
    return true;
  });

  await scenario(async ({mobile,requests,send,last,unavailable})=>{
    await send(intro);
    await last().getByRole("link",{name:/黄帝内经/}).waitFor();
    await send(failed);
    await unavailable();
    await send(citation);
    await last().getByRole("link",{name:/黄帝内经/}).waitFor();
    assert.equal(requests.at(-1).cited,"after-meal");
    await mobile.getByRole("button",{name:"新对话",exact:true}).tap();
    await send(citation);
    await last().getByText(/没有能对应的上一条引文/).waitFor();
    assert.equal(requests.at(-1).cited,null);
    assert.equal(await mobile.evaluate(()=>localStorage.getItem("yang-local-sessions-v2")),null);
  },async (route,_body,index)=>{
    if(index===1){
      await route.fulfill({json:{kind:"answer",topic:"after-meal",step:"有出处的合成回答",remembered:false}});
      return true;
    }
    if(index!==2)return false;
    await route.abort("failed");
    return true;
  });
  console.log("Pixel 7: a 503 preserves short guided follow-ups, and a network error preserves the last cited source; safe resets still clear context.");
}finally{await browser.close();}
