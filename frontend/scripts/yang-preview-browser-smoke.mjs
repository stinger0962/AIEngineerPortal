import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { isAbsolute } from "node:path";
import { pathToFileURL } from "node:url";

// Optional Playwright installed in an isolated QA directory; no app dependency.
const base = new URL(process.argv[2]);
assert.ok(base.protocol === "http:" && base.hostname === "127.0.0.1" && base.port &&
  base.pathname === "/" && !base.search && !base.hash && !base.username && !base.password,
  "Use an explicit loopback preview URL.");
const entry = process.env.PLAYWRIGHT_QA_MODULE;
assert.ok(entry && isAbsolute(entry), "Set PLAYWRIGHT_QA_MODULE to playwright/index.mjs.");
const { chromium, devices } = await import(pathToFileURL(entry).href);
const executablePath = process.env.PLAYWRIGHT_QA_CHROMIUM;
assert.ok(!executablePath || isAbsolute(executablePath), "Chromium path must be absolute.");
const browser = await chromium.launch(executablePath ? { executablePath } : {});
try {
  const context = await browser.newContext({ ...devices["Pixel 7"], acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  const postWrites = [];
  page.on("request", (request) => { if (request.method() !== "GET" && request.method() !== "HEAD") postWrites.push(request.method()); });
  const storage = () => page.evaluate(() => sessionStorage.getItem("yang-demo-notes-v1"));
  const heading = (name) => page.getByRole("heading", { name, exact: true }).waitFor();
  const compact = () => page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  assert.equal((await page.goto(new URL("/toolkits", base).href))?.status(), 200);
  await page.locator('a[href="/toolkits/yang"]').click();
  await heading("养｜中医养生");
  await page.locator("summary").filter({ hasText: "浏览古籍目录" }).click();
  await page.getByLabel("按书名筛选").selectOption("食鉴本草");
  await page.getByRole("link", { name: "食鉴本草 · 谷 · 粳米" }).waitFor();
  assert.equal(await page.getByRole("link", { name: "随息居饮食谱 · 穀食類 · 秔米" }).count(), 0);
  const chapterPicker = page.getByLabel("直接选篇章（内测）");
  if (process.argv[3] === "public") {
    assert.equal(await chapterPicker.count(), 0);
  } else {
    const chapterId = await chapterPicker.locator("option").nth(1).getAttribute("value");
    assert.ok(chapterId);
    await chapterPicker.selectOption(chapterId);
    const selectedSource = page.getByRole("link", { name: "查看原文出处" });
    await selectedSource.waitFor();
    assert.equal(await selectedSource.getAttribute("href"), await page.getByRole("link", { name: "食鉴本草 · 谷 · 粳米" }).getAttribute("href"));
    await page.getByLabel("按书名筛选").selectOption("随息居饮食谱");
    assert.equal(await chapterPicker.inputValue(), "");
    assert.equal(await selectedSource.count(), 0);
  }
  await page.locator("summary").filter({ hasText: "浏览古籍目录" }).click();
  if (process.argv[3] === "public") {
    assert.equal(await page.getByRole("textbox").count(), 0);
    assert.equal(await page.getByRole("button", { name: "查看回答" }).count(), 0);
    await page.getByRole("button", { name: "秔米和粳米有什么区别？" }).click();
  } else {
    await page.getByLabel("你的问题").fill("秔米和粳米有什么区别？");
    await page.getByRole("button", { name: "查看回答" }).click();
  }
  await heading("古籍里的「秔」也写作「粳」");
  const grainCitation = page.getByRole("article").getByRole("link", { name: "随息居饮食谱 · 穀食類 · 秔米" });
  await grainCitation.waitFor();
  assert.match(decodeURIComponent(await grainCitation.getAttribute("href")), /#:~:text=秔米（亦作粳）$/u);
  await page.getByRole("article").getByRole("link", { name: "食鉴本草 · 谷 · 粳米" }).waitFor();
  await page.getByRole("button", { name: "古籍怎样看待日常饮食和作息？" }).click();
  await page.getByRole("link", { name: "试存一条虚构养生笔记" }).click();
  await heading("养生笔记");
  const save = page.getByRole("button", { name: "保存样本" });
  const profile = page.getByLabel("选择虚构档案");
  const mealRow = page.getByText("样本：记录用餐时间", { exact: false }).filter({ visible: true });
  const deleteMeal = page.getByRole("button", { name: "删除 2026-12-01 样本：记录用餐时间" });
  assert.equal(await profile.inputValue(), "");
  assert.equal(await save.isDisabled(), true);
  assert.equal(await storage(), null);

  await profile.selectOption("beta");
  await heading("虚构档案 B · 时间线");
  await save.click();
  await deleteMeal.waitFor();
  const dimensions = await compact();
  assert.ok(dimensions.width < 450 && dimensions.scrollWidth <= dimensions.width, JSON.stringify(dimensions));

  await profile.selectOption("alpha");
  await heading("虚构档案 A · 时间线");
  assert.equal(await deleteMeal.count(), 0);
  await page.reload();
  await heading("养生笔记");
  await profile.selectOption("beta");
  await deleteMeal.waitFor();
  assert.ok(await mealRow.count() > 0);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "导出当前虚构档案" }).click(),
  ]);
  assert.equal(download.suggestedFilename(), "yang-demo-beta.json");
  const payload = JSON.parse(await readFile(await download.path(), "utf8"));
  assert.deepEqual(payload, {
    demo: true,
    profile: "虚构档案 B",
    dietaryNote: "演示禁忌：花生",
    timeline: [
      { date: "2026-12-01", observation: "样本：记录用餐时间" },
      { date: "2026-11-29", observation: "样本：记录睡眠作息" },
    ],
  });
  await deleteMeal.click();
  await deleteMeal.waitFor({ state: "detached" });
  await page.reload();
  await heading("养生笔记");
  await profile.selectOption("beta");
  await heading("虚构档案 B · 时间线");
  assert.equal(await deleteMeal.count(), 0);
  assert.deepEqual(JSON.parse(await storage()), {
    version: 1,
    alpha: [{ date: "2026-11-28", observation: "water" }],
    beta: [{ date: "2026-11-29", observation: "sleep" }],
  });
  assert.deepEqual(postWrites, []);
  console.log("Yang mobile preview: save, isolation, reload, real JSON download and deletion passed.");
} finally {
  await browser.close();
}
