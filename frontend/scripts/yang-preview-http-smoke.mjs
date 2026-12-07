import assert from "node:assert/strict";

const [mode, url] = process.argv.slice(2);
assert.ok(mode === "enabled" || mode === "disabled", "Choose enabled or disabled.");
const base = new URL(url);
assert.ok(base.protocol === "http:" && base.hostname === "127.0.0.1" &&
  base.port && base.pathname === "/" && !base.search && !base.hash &&
  !base.username && !base.password, "Run only against an explicit loopback server.");
const get = (path) => fetch(new URL(path, base), { redirect: "error", signal: AbortSignal.timeout(45_000) });

const index = await get("/toolkits");
assert.equal(index.status, 200);
const indexHtml = await index.text();
assert.equal(indexHtml.includes("/toolkits/yang"), mode === "enabled");

for (const [path, heading] of [
  ["/toolkits/yang", "养｜中医养生"],
  ["/toolkits/yang/notes", "导出当前虚构档案"],
  ["/toolkits/yang/notes?sample=meal", "先选择这条样本要存到哪个档案"],
]) {
  const response = await get(path);
  assert.equal(response.status, mode === "enabled" ? 200 : 404, path);
  if (mode === "enabled") {
    const html = await response.text();
    assert.ok(html.includes(heading), path);
    if (path.endsWith("?sample=meal")) assert.equal(html.includes("虚构档案 A · 时间线"), false);
  }
}

console.log("Yang loopback route smoke passed:", mode);
