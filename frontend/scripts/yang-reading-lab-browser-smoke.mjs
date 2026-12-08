import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { isAbsolute } from "node:path";
const base=new URL(process.argv[2]);
assert.ok(base.protocol==="http:"&&base.hostname==="127.0.0.1"&&base.port&&base.pathname==="/"&&!base.search&&!base.hash&&!base.username&&!base.password);
const entry=process.env.PLAYWRIGHT_QA_MODULE;
assert.ok(entry&&isAbsolute(entry));
const {chromium,devices}=await import(pathToFileURL(entry).href);
const executablePath=process.env.PLAYWRIGHT_QA_CHROMIUM;
const browser=await chromium.launch(executablePath?{executablePath}:{});
try {
  const context=await browser.newContext(devices["Pixel 7"]);
  const page=await context.newPage();
  const recorded=[];
  const canary="YANG_LITERAL_LOCAL_ONLY_8957";
  const leaked=[];
  const carriesCanary=(raw)=>{
    try{return decodeURIComponent(raw).includes(canary);}
    catch{return raw.includes(canary);}
  };
  page.on("request",r=>{
    recorded.push({url:r.url(),method:r.method()});
    if(carriesCanary(r.url())||carriesCanary(r.postData()??"")||Object.values(r.headers()).some(carriesCanary))
      leaked.push("http");
  });
  page.on("websocket",ws=>{
    if(carriesCanary(ws.url())) leaked.push("websocket-url");
    ws.on("framesent",({payload})=>{if(carriesCanary(String(payload))) leaked.push("websocket-frame");});
  });
  const go=path=>page.goto(new URL(path,base).href);
  assert.equal((await go("/toolkits/yang"))?.status(),200);
  const release=process.argv[3]==="release";
  {
    assert.equal(await page.getByRole("link",{name:/试用日常养生问答/}).getAttribute("href"),"/toolkits/yang/lab/consult");
    await page.getByRole("link",{name:"打开养示例工作台"}).click();
    await page.getByRole("heading",{name:"查资料和记生活，分开用"}).waitFor();
    const shots=process.env.YANG_LAB_SCREENSHOT_DIR;
    if (shots) {
      assert.ok(isAbsolute(shots));
      await page.addStyleTag({content:"nextjs-portal { visibility: hidden; }"});
      await page.screenshot({path:shots+"/yang-workbench-mobile.png",fullPage:true});
    }
    const consult=page.getByRole("link",{name:/日常养生问答/});
    await consult.tap();
    await page.getByRole("heading",{name:"今天哪里不太舒服？"}).waitFor();
    const answer=page.getByRole("region",{name:"本次示例回复"});
    const memoryArea=page.getByRole("region",{name:"演示记忆"});
    const storageKey="yang-consult-demo-format-v1";
    const saved=()=>page.evaluate(key=>sessionStorage.getItem(key),storageKey);
    const ask=async name=>{
      await page.getByRole("button",{name,exact:true}).tap();
      if (!release) await page.getByRole("button",{name:"看一条建议"}).tap();
    };
    if (release) assert.equal(await page.getByRole("textbox").count(),0);
    await ask("饭后犯困");
    await answer.getByText(/不是天旋地转或快晕倒/).waitFor();
    await page.waitForFunction(()=>document.activeElement?.getAttribute("aria-label")==="本次示例回复");
    assert.equal(await page.getByRole("link",{name:"查看或管理记忆"}).getAttribute("href"),"#yang-demo-memory");
    if (shots) {
      await page.addStyleTag({content:"nextjs-portal { visibility: hidden; }"});
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.waitForFunction(()=>window.scrollY===0);
      await page.screenshot({path:shots+"/yang-consult-mobile.png",fullPage:true});
    }
    await page.setViewportSize({width:320,height:740});
    const consultWidth=await page.evaluate(()=>[document.documentElement.clientWidth,document.documentElement.scrollWidth]);
    assert.deepEqual(consultWidth,[320,320]);
    await page.setViewportSize(devices["Pixel 7"].viewport);
    assert.equal(await answer.getByRole("link",{name:/克利夫兰诊所/}).getAttribute("href"),"https://my.clevelandclinic.org/health/articles/food-coma");
    assert.equal(await saved(),null);
    await memoryArea.getByRole("button",{name:"试试保存偏好"}).tap();
    await memoryArea.getByRole("button",{name:"不保存"}).tap();
    assert.equal(await saved(),null);
    await memoryArea.getByRole("button",{name:"试试保存偏好"}).tap();
    await memoryArea.getByRole("button",{name:"记住这项偏好"}).tap();
    assert.equal(await saved(),'{"A":"concise"}');
    await page.reload();
    await memoryArea.getByText("已记住：先看一个行动",{exact:true}).waitFor();
    if (!release) assert.equal(await page.getByRole("textbox",{name:"用一句话描述示例里的感受"}).inputValue(),"");
    await ask("口干舌燥");
    await answer.getByText(/口干不等于上火或阴虚/).waitFor();
    assert.equal(await answer.getByRole("listitem").count(),1);
    await answer.getByText("本次使用的记忆：先看一个行动",{exact:true}).waitFor();
    assert.equal(await answer.getByRole("link",{name:/美国国立牙科/}).getAttribute("href"),"https://www.nidcr.nih.gov/health-info/dry-mouth");
    await memoryArea.getByLabel("虚构档案").selectOption("B");
    assert.equal(await answer.count(),0);
    await ask("口干舌燥");
    assert.equal(await answer.getByRole("listitem").count(),2);
    assert.equal(await answer.getByText(/本次使用的记忆/).count(),0);
    await memoryArea.getByLabel("虚构档案").selectOption("A");
    await memoryArea.getByRole("button",{name:"修改偏好"}).tap();
    await memoryArea.getByLabel("下次回复").selectOption("standard");
    await memoryArea.getByRole("button",{name:"记住这项偏好"}).tap();
    assert.equal(await saved(),'{"A":"standard"}');
    await memoryArea.getByRole("button",{name:"删除偏好"}).tap();
    assert.equal(await saved(),null);
    await ask("晕碳");
    await answer.getByRole("heading",{name:"你说的「晕碳」，是犯困还是头晕？"}).waitFor();
    await page.waitForFunction(()=>document.activeElement?.getAttribute("aria-label")==="本次示例回复");
    assert.equal(await answer.getByRole("listitem").count(),0);
    assert.equal(await saved(),null);
    await answer.getByRole("button",{name:"只是想睡，不头晕"}).tap();
    await answer.getByText(/不是天旋地转或快晕倒/).waitFor();
    await ask("晕碳");
    await answer.getByRole("button",{name:"头晕、快晕倒或分不清"}).tap();
    await answer.getByText("这句不在当前演示范围内",{exact:true}).waitFor();
    assert.equal(await answer.getByRole("listitem").count(),0);
    assert.equal(await answer.getByRole("complementary",{name:"演示食材搭配"}).count(),0);
    if (!release) {
    const mixed=page.getByRole("textbox",{name:"用一句话描述示例里的感受"});
    await mixed.fill("晕碳，还眼前发黑");
    await page.getByRole("button",{name:"看一条建议"}).tap();
    await answer.getByText("这句不在当前演示范围内",{exact:true}).waitFor();
    assert.equal(await answer.getByRole("button",{name:"只是想睡，不头晕"}).count(),0);
    }
    await ask("饭后头晕");
    await answer.getByText("这句不在当前演示范围内",{exact:true}).waitFor();
    assert.equal(await answer.getByRole("listitem").count(),0);
    assert.equal(await saved(),null);
    if (!release) {
    const draft=page.getByRole("textbox",{name:"用一句话描述示例里的感受"});
    await draft.fill(canary);
    await page.getByRole("button",{name:"看一条建议"}).tap();
    assert.equal(await draft.inputValue(),"");
    assert.equal(await saved(),null);
    assert.equal(await page.evaluate(marker =>
      [sessionStorage,localStorage].some(store => Object.entries(store).some(
        ([key,value])=>key.includes(marker)||value.includes(marker)
      )),canary),false);
    }
    const foodBox=page.getByRole("complementary",{name:"演示食材搭配"});
    const foodKey="yang-consult-fictional-food-v1";
    const savedFood=()=>page.evaluate(key=>localStorage.getItem(key),foodKey);
    await ask("饭后犯困");
    await foodBox.getByText(/搭配示例：豆腐/).waitFor();
    await memoryArea.getByRole("button",{name:"试试保存忌口"}).tap();
    await memoryArea.getByRole("button",{name:"不保存忌口"}).tap();
    assert.equal(await savedFood(),null);
    await memoryArea.getByRole("button",{name:"试试保存忌口"}).tap();
    await memoryArea.getByRole("button",{name:"记住这条演示忌口"}).tap();
    assert.equal(await savedFood(),'{"A":"soy"}');
    await ask("饭后犯困");
    await foodBox.getByText(/搭配示例：鸡蛋/).waitFor();
    await foodBox.getByText("本次使用的忌口记忆：不吃豆制品。",{exact:true}).waitFor();
    await memoryArea.getByLabel("虚构档案").selectOption("B");
    await ask("饭后犯困");
    await foodBox.getByText(/搭配示例：豆腐/).waitFor();
    assert.equal(await foodBox.getByText(/本次使用的忌口记忆/).count(),0);
    const fresh=await page.context().newPage();
    try {
      await fresh.goto(new URL("/toolkits/yang/lab/consult",base).href);
      assert.equal(await fresh.evaluate(()=>window.opener===null),true);
      assert.equal(await fresh.evaluate(key=>sessionStorage.getItem(key),storageKey),null);
      await fresh.getByText("已记住：不吃豆制品",{exact:true}).waitFor();
      const askAgain=async()=>{
        await fresh.getByRole("button",{name:"饭后犯困",exact:true}).tap();
        if (!release) await fresh.getByRole("button",{name:"看一条建议"}).tap();
      };
      await askAgain();
      const laterFood=fresh.getByRole("complementary",{name:"演示食材搭配"});
      await laterFood.getByText(/搭配示例：鸡蛋/).waitFor();
      await fresh.getByRole("button",{name:"修改演示忌口"}).tap();
      await fresh.getByLabel("不吃哪种食物").selectOption("egg");
      await fresh.getByRole("button",{name:"记住这条演示忌口"}).tap();
      await askAgain();
      await laterFood.getByText(/搭配示例：豆腐/).waitFor();
      await laterFood.getByText("本次使用的忌口记忆：不吃鸡蛋。",{exact:true}).waitFor();
      await page.getByRole("region",{name:"演示记忆"}).getByLabel("虚构档案").selectOption("A");
      await memoryArea.getByRole("button",{name:"修改演示忌口"}).tap();
      await memoryArea.getByLabel("不吃哪种食物").selectOption("soy");
      await fresh.getByRole("button",{name:"删除演示忌口"}).tap();
      await memoryArea.getByText("没有保存的演示忌口",{exact:true}).waitFor();
      assert.equal(await memoryArea.getByRole("button",{name:"记住这条演示忌口"}).count(),0,"stale food editor must close");
      await ask("饭后犯困");
      assert.equal(await foodBox.getByText(/本次使用的忌口记忆/).count(),0);
      await askAgain();
      assert.equal(await laterFood.getByText(/本次使用的忌口记忆/).count(),0);
      assert.equal(await savedFood(),null);
    } finally {await fresh.close();}
    const obsKey="yang-consult-fictional-observation-v1";
    const obsStored=()=>page.evaluate(key=>localStorage.getItem(key),obsKey);
    await memoryArea.getByLabel("虚构档案").selectOption("A");
    await ask("反馈尝试结果");
    await answer.getByRole("heading",{name:"要记住这次尝试的结果吗？"}).waitFor();
    assert.equal(await obsStored(),null);
    await answer.getByRole("button",{name:"这次不记"}).tap();
    assert.equal(await obsStored(),null);
    await ask("反馈尝试结果");
    await memoryArea.getByLabel("虚构档案").selectOption("B");
    assert.equal(await answer.count(),0);
    assert.equal(await obsStored(),null);
    await memoryArea.getByLabel("虚构档案").selectOption("A");
    await ask("反馈尝试结果");
    await answer.getByRole("button",{name:"记住这条观察"}).tap();
    await page.getByText("已记住。下次问饭后犯困时会参考这条观察。",{exact:true}).waitFor();
    assert.equal(await obsStored(),'{"A":"no-difference"}');
    await page.reload();
    await memoryArea.getByText("已记住：试过少量午餐，困倦没有明显变化",{exact:true}).waitFor();
    await ask("饭后犯困");
    await answer.getByRole("heading",{name:"先观察规律，不用一再减饭量"}).waitFor();
    assert.equal(await answer.getByText(/先把午餐份量稍微减小/).count(),0);
    assert.equal(await answer.getByRole("complementary",{name:"演示食材搭配"}).count(),0);
    await ask("口干舌燥");
    assert.equal(await answer.getByText(/本次使用的观察/).count(),0);
    await memoryArea.getByLabel("虚构档案").selectOption("B");
    await ask("饭后犯困");
    await answer.getByRole("heading",{name:"先试着调整一顿饭，不用戒主食"}).waitFor();
    await memoryArea.getByLabel("虚构档案").selectOption("A");
    await memoryArea.getByRole("button",{name:"修改演示观察"}).tap();
    await memoryArea.getByLabel("选择示例观察").selectOption("less-sleepy");
    await memoryArea.getByRole("button",{name:"确认记住这条观察"}).tap();
    await ask("饭后犯困");
    await answer.getByText(/一次变化不能说明原因/).waitFor();
    await memoryArea.getByRole("button",{name:"修改演示观察"}).tap();
    await memoryArea.getByLabel("选择示例观察").selectOption("no-difference");
    const otherObsTab=await page.context().newPage();
    try {
      await otherObsTab.goto(new URL("/toolkits/yang/lab/consult",base).href);
      await otherObsTab.getByRole("button",{name:"删除演示观察"}).tap();
      await memoryArea.getByText("没有保存的演示观察",{exact:true}).waitFor();
      assert.equal(await memoryArea.getByRole("button",{name:"确认记住这条观察"}).count(),0,"stale observation editor must close");
      assert.equal(await obsStored(),null);
    } finally {await otherObsTab.close();}
    assert.equal(await obsStored(),null);
    await ask("饭后犯困");
    await answer.getByRole("heading",{name:"先试着调整一顿饭，不用戒主食"}).waitFor();
    // Hold the storage notification until after an attempted confirmation.
    // Directly checking the current value must also prevent resurrection.
    const delayedTab=await page.context().newPage();
    try {
      await delayedTab.addInitScript(key=>{
        window.addEventListener("storage",event=>{
          if(event.key===key) event.stopImmediatePropagation();
        },true);
      },obsKey);
      await ask("反馈尝试结果");
      await answer.getByRole("button",{name:"记住这条观察"}).tap();
      await delayedTab.goto(new URL("/toolkits/yang/lab/consult",base).href);
      await delayedTab.getByRole("button",{name:"修改演示观察"}).tap();
      await memoryArea.getByRole("button",{name:"删除演示观察"}).tap();
      await delayedTab.getByRole("button",{name:"确认记住这条观察"}).tap();
      await delayedTab.getByText("这条观察已经变更，请重新确认。",{exact:true}).waitFor();
      assert.equal(await obsStored(),null);
    } finally {await delayedTab.close();}
    await page.getByRole("link",{name:"← 养示例工作台"}).tap();
    await page.getByRole("heading",{name:"查资料和记生活，分开用"}).waitFor();
    const note=page.getByRole("link",{name:/查看虚构生活记录/});
    assert.equal(await note.getAttribute("href"),"/toolkits/yang/notes");
    const books=page.getByRole("link",{name:/查古籍原文/});
    assert.equal(await books.getAttribute("href"),"/toolkits/yang/lab/books");
    await note.click();
    await page.getByRole("heading",{name:"养生笔记",exact:true}).waitFor();
    await page.getByLabel("选择虚构档案").selectOption("beta");
    await page.getByRole("region",{name:"一周饮食与餐后感受"}).getByRole("heading").waitFor();
    await page.getByRole("button",{name:"保存样本"}).click();
    const storage=await page.evaluate(()=>sessionStorage.getItem("yang-demo-notes-v1"));
    assert.ok(storage);
    await page.addInitScript(() => {
      window.yangFixtureReads = 0;
      const original = Storage.prototype.getItem;
      Storage.prototype.getItem = function (key) {
        if (key === "yang-demo-notes-v1") window.yangFixtureReads += 1;
        return original.call(this, key);
      };
    });
    await go("/toolkits/yang/lab");
    const before=recorded.length;
    await page.getByRole("link",{name:"先看一个对照：《山居四要》的摄生与养生"}).tap();
    await page.getByRole("complementary",{name:"《山居四要》对照解读"}).getByText(/人事、起居和劳逸/).waitFor();
    await page.getByRole("region",{name:"当前选录的原文与出处"}).getByText(/人事儀則、興居防範/).waitFor();
    await page.getByRole("region",{name:"对照选录的原文与出处"}).getByText(/具飲食宜制/).waitFor();
    await page.getByLabel("按书名筛选").selectOption("保生心鉴");
    assert.equal(await page.getByRole("region",{name:"对照选录的原文与出处"}).count(),0);
    await go("/toolkits/yang/lab/books?example=shanju&example=shanju");
    assert.equal(await page.getByRole("complementary",{name:"《山居四要》对照解读"}).count(),0);
    assert.equal(await page.getByLabel("按书名筛选").inputValue(),"");
    await go("/toolkits/yang/lab");
    await page.getByRole("link",{name:/查古籍原文/}).click();
    await page.getByRole("heading",{name:"查古籍原文",exact:true}).waitFor();
    assert.equal(await page.getByRole("textbox").count(),0);
    const examples=page.getByRole("region",{name:"书目核对示例"});
    const volume=examples.locator("details").filter({hasText:"《饮膳正要》是三卷还是八卷？"});
    await volume.locator("summary").tap();
    await volume.getByText("这份目录著录《饮膳正要》三卷。八卷是《饮食须知》的卷数。",{exact:true}).waitFor();
    assert.deepEqual(await volume.locator("blockquote").allTextContents(),[
      "「飮膳正要三卷〈浙江范懋柱家天一閣藏本〉」","「飮食須知八卷〈編修程晉芳家藏本〉」",
    ]);
    assert.match(decodeURIComponent(await volume.getByRole("link").getAttribute("href")),/卷116#:~:text=飮膳正要三卷/u);
    await volume.locator("summary").tap();
    const author=examples.locator("details").filter({hasText:"和斯辉与忽思慧是两位合著者吗？"});
    await author.locator("summary").tap();
    await author.getByText(/这条目录没有列两位合著者/).waitFor();
    assert.match(await author.locator("blockquote").textContent(),/原作忽思慧今改正/u);
    await author.locator("summary").tap();
    const holding=examples.locator("details").filter({hasText:"知道是天一阁藏本，就能确定索书号吗？"});
    await holding.locator("summary").tap();
    await holding.getByText("不能。这条目录记载的是浙江范懋柱家天一阁藏本，没有提供索书号。",{exact:true}).waitFor();
    await holding.locator("summary").tap();
    const filter = page.getByRole("searchbox",{name:"筛选书名或篇章"});
    await filter.fill("我口干，保生心鑑怎么治");
    await page.getByText("没有匹配篇章。请换个书名或清除关键词。",{exact:true}).waitFor();
    assert.equal(await page.getByRole("link",{name:/保生心鉴 ·/}).count(),0);
    await filter.fill("保生心鑑 序");
    await page.getByText("找到 3 条目录条目",{exact:true}).waitFor();
    assert.equal(await page.getByRole("link",{name:/保生心鉴 ·/}).count(),3);
    const targetName = "保生心鉴 · 序 · 命善圖者繕形摹寫";
    const resultOpen = page.getByRole("button", {name: "在本页打开：" + targetName});
    const catalogueUrl = page.url();
    await resultOpen.click();
    const target = page.getByRole("heading", {name: targetName, exact: true});
    await page.waitForFunction(text => document.activeElement?.textContent?.trim() === text, targetName);
    assert.equal(await target.count(), 1);
    assert.equal(page.url(), catalogueUrl);
    assert.equal(await filter.inputValue(), "保生心鑑 序");
    assert.match(decodeURIComponent(await page.getByRole("link",{name:"查看原文出处"}).getAttribute("href")),/#:~:text=命善圖者繕形摹寫/u);
    // Reopening a card must still bring focus back to the same selected record.
    await resultOpen.click();
    await page.waitForFunction(text => document.activeElement?.textContent?.trim() === text, targetName);
    await page.getByRole("button",{name:"返回原搜索结果",exact:true}).click();
    await page.waitForFunction(name => document.activeElement?.getAttribute("aria-label") === name, "在本页打开：" + targetName);
    assert.equal(await page.getByLabel("按书名筛选").inputValue(),"");
    assert.equal(await filter.inputValue(), "保生心鑑 序");
    assert.equal(await target.count(),0);
    // A broad search can contain more than one book. Returning restores the full list.
    await filter.fill("序");
    const allMatches = await page.getByRole("button",{name:/在本页打开/}).count();
    assert.ok(allMatches > 3);
    await resultOpen.click();
    assert.equal(await page.getByRole("button",{name:/在本页打开/}).count(),3);
    await page.getByRole("button",{name:"返回原搜索结果",exact:true}).click();
    assert.equal(await page.getByRole("button",{name:/在本页打开/}).count(),allMatches);
    assert.equal(await filter.inputValue(),"序");
    await resultOpen.click();
    await filter.fill("完全找不到");
    assert.equal(await page.getByRole("button",{name:"返回原搜索结果",exact:true}).count(),0);
    assert.equal(await resultOpen.count(),0);
    assert.equal(await target.count(),0);
    assert.equal(await page.getByRole("link",{name:"查看原文出处"}).count(),0);
    await page.getByLabel("按书名筛选").selectOption("");
    await page.getByRole("button",{name:"清除关键词"}).click();
    await page.getByText("找到 20 条目录条目",{exact:true}).waitFor();
    assert.equal(await page.getByLabel("选择虚构档案").count(),0);
    await page.getByLabel("按书名筛选").selectOption("山居四要");
    await page.getByLabel("直接选篇章（内测）").selectOption({label:"序 · 具飲食宜制，精慎去取之法，以節嗜欲也"});
    const holdingRecord=page.getByRole("complementary",{name:"独立馆藏目录"});
    await holdingRecord.getByText(/索书号 308 07365/).waitFor();
    assert.equal(new URL(await holdingRecord.getByRole("link",{name:"查看馆藏记录"}).getAttribute("href")).origin,"https://rbook.ncl.edu.tw");
    assert.equal(new URL(await page.getByRole("link",{name:"查看原文出处"}).getAttribute("href")).origin,"https://jicheng.tw");
    await page.getByLabel("按书名筛选").selectOption("食鉴本草");
    const picker=page.getByLabel("直接选篇章（内测）");
    const value=await picker.locator("option").nth(1).getAttribute("value");
    await picker.selectOption(value);
    const href=await page.getByRole("link",{name:"查看原文出处"}).getAttribute("href");
    assert.match(decodeURIComponent(href),/食鑑本草.*#:~:text=〖粳米〗/u);
    await page.getByLabel("按书名筛选").selectOption("随息居饮食谱");
    assert.equal(await page.getByRole("link",{name:"查看原文出处"}).count(),0);
    assert.equal(await holdingRecord.count(),0);
    await page.getByLabel("按书名筛选").selectOption("保生心鉴");
    await picker.selectOption({label:"序 · 計總三十二圖"});
    assert.match(decodeURIComponent(await page.getByRole("link",{name:"查看原文出处"}).getAttribute("href")),/保生心鑑.*#:~:text=計總三十二圖/u);
    await picker.selectOption({label:"序 · 命善圖者繕形摹寫"});
    assert.match(decodeURIComponent(await page.getByRole("link",{name:"查看原文出处"}).getAttribute("href")),/保生心鑑.*#:~:text=命善圖者繕形摹寫/u);
    // Explicit copy through Chromium's clipboard; permission denial has a manual fallback.
    await page.context().grantPermissions(["clipboard-read","clipboard-write"],{origin:base.origin});
    await picker.selectOption({label:"序 · 正德丙寅春王正月古南沙鐵峰居士序"});
    const card=page.getByRole("region",{name:"当前选录的原文与出处"});
    await card.getByText(/推算公历年份/).waitFor();
    await card.getByRole("button",{name:"复制原文和出处"}).click();
    await card.getByText("已复制原文和出处。").waitFor();
    const copied=await page.evaluate(()=>navigator.clipboard.readText());
    assert.match(copied,/原文：「正德丙寅春王正月古南沙鐵峰居士序」/u);
    assert.match(copied,/目录版本：reading-lab/u);
    assert.match(decodeURIComponent(copied),/#:~:text=正德丙寅春王正月古南沙鐵峰居士序/u);
    assert.doesNotMatch(copied,/1506|公历|虚构档案|我口干/u);
    await picker.selectOption({label:"序 · 命善圖者繕形摹寫"});
    assert.equal(await card.getByText("已复制原文和出处。").count(),0);
    await page.evaluate(()=>Object.defineProperty(navigator.clipboard,"writeText",{
      configurable:true,value:async()=>{throw new DOMException("Permission denied","NotAllowedError");}
    }));
    await card.getByRole("button",{name:"复制原文和出处"}).click();
    await card.getByText("浏览器未能自动复制，可以手动选取。").waitFor();
    const selectable=card.getByRole("textbox",{name:"可手动复制的原文和出处"});
    assert.equal(await selectable.getAttribute("readonly"),"");
    assert.match(await selectable.inputValue(),/原文：「命善圖者繕形摹寫」/u);
    await filter.fill("凡例");
    assert.equal(await page.getByRole("link",{name:"查看原文出处"}).count(),0);
    await page.getByRole("button",{name:"清除关键词"}).click();
    await picker.selectOption({label:"序 · 正德丙寅春王正月古南沙鐵峰居士序"});
    if (shots) {
      // Only hide the developer HUD from the screenshot, not from actual UI.
      await page.addStyleTag({content:"nextjs-portal { visibility: hidden; }"});
      await page.screenshot({path:shots+"/yang-catalog-mobile.png",fullPage:true});
    }
    await page.getByLabel("按书名筛选").selectOption("本草择要纲目");
    await picker.selectOption({label:"序一"});
    await page.getByText("对照同书的另一段",{exact:true}).click();
    const secondPicker=page.getByLabel("选择第二段原文");
    assert.deepEqual(await secondPicker.locator("option").allTextContents(),["暂不选择","凡例"]);
    await secondPicker.selectOption({label:"凡例"});
    const original=page.getByRole("region",{name:"当前选录的原文与出处"});
    const compared=page.getByRole("region",{name:"对照选录的原文与出处"});
    await original.getByText("「今擇要僅三百五十餘種」",{exact:true}).waitFor();
    await compared.getByText("「此擇必用要藥凡三百五十六種」",{exact:true}).waitFor();
    assert.match(decodeURIComponent(await original.getByRole("link",{name:"查看原文出处"}).getAttribute("href")),/#:~:text=今擇要/u);
    assert.match(decodeURIComponent(await compared.getByRole("link",{name:"查看原文出处"}).getAttribute("href")),/#:~:text=此擇必用/u);
    await secondPicker.selectOption({label:"暂不选择"});
    assert.equal(await compared.count(),0);
    await secondPicker.selectOption({label:"凡例"});
    await filter.fill("凡例");
    assert.equal(await compared.count(),0);
    assert.equal(await original.count(),0);
    assert.equal(await secondPicker.count(),0);
    await page.getByLabel("按书名筛选").selectOption("保生心鉴");
    await page.getByRole("button",{name:"在本书选录中查原句"}).tap();
    const quoteSearch = page.getByRole("searchbox",{name:"查找原句"});
    await quoteSearch.fill("「計總三十二圖」");
    await page.getByText("找到 1 条目录条目",{exact:true}).waitFor();
    await page.getByRole("button",{name:"在本页打开：保生心鉴 · 序 · 計總三十二圖"}).tap();
    const found = page.getByRole("region",{name:"当前选录的原文与出处"});
    await found.getByText("「計總三十二圖」",{exact:true}).waitFor();
    await page.getByRole("button",{name:"返回原搜索结果",exact:true}).tap();
    assert.equal(await quoteSearch.inputValue(),"「計總三十二圖」");
    await quoteSearch.fill(canary);
    await page.getByText("已选录的原文中没有匹配。不代表整本书没有。",{exact:true}).waitFor();
    assert.equal(await quoteSearch.inputValue(),canary);
    assert.equal(await page.evaluate(marker =>
      [sessionStorage,localStorage].some(store => Object.entries(store).some(
        ([key,value])=>key.includes(marker)||value.includes(marker)
      )),canary),false);
    await quoteSearch.fill("其餘列了什麼");
    await page.getByText("已选录的原文中没有匹配。不代表整本书没有。",{exact:true}).waitFor();
    assert.equal(await found.count(),0);
    await page.getByLabel("按书名筛选").selectOption("本草择要纲目");
    assert.equal(await quoteSearch.count(),0);
    assert.equal(await filter.inputValue(),"");
    assert.equal(await page.evaluate(()=>window.yangFixtureReads),0);
    assert.equal(await page.evaluate(()=>sessionStorage.getItem("yang-demo-notes-v1")),storage);
    assert.ok(recorded.slice(before).every(r=>["GET","HEAD"].includes(r.method)&&new URL(r.url).origin===base.origin));
    assert.deepEqual(leaked,[],"Synthetic quote-search marker must never leave the app");
    const dims=await page.evaluate(()=>[document.documentElement.clientWidth,document.documentElement.scrollWidth]);
    assert.ok(dims[0]<450&&dims[1]===dims[0],String(dims));
    console.log("Reading lab: separate mobile entry points, exact source and no network writes verified.");
  }
} finally {await browser.close();}
