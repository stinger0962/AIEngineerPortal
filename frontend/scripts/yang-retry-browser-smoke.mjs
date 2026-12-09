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
}finally{await browser.close();}
