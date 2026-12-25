// Use the installed project compiler so CI Node 20 and 22 can load the helper.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const ts = require("typescript");
const { test } = require("node:test");
const filename = join(__dirname, "../src/lib/youtube-url.ts");
const compiled = ts.transpileModule(readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
const exportsObj = {};
new Function("exports", compiled)(exportsObj);
const { isYoutubeVideoUrl } = exportsObj;

test("copied Shorts and ordinary video links enable the video tools", () => {
  for (const url of [
    "https://www.youtube.com/shorts/aB1cD2eF3g4?si=fixture",
    " https://m.youtube.com/shorts/aB1cD2eF3g4?feature=share ",
    "youtube.com/shorts/aB1cD2eF3g4",
    "https://www.youtube.com/watch?v=aB1cD2eF3g4",
    "https://www.youtube.com/watch?v=aB1cD2eF3g4&t=30s",
    "https://youtu.be/aB1cD2eF3g4?si=fixture",
    "https://www.youtube.com/watch?app=desktop&v=aB1cD2eF3g4&t=30s",
    "https://www.youtube.com/live/aB1cD2eF3g4?feature=share",
    "https://www.youtube.com/embed/aB1cD2eF3g4",
    "https://music.youtube.com/watch?v=aB1cD2eF3g4&list=x",
    "看看这个视频 https://youtu.be/aB1cD2eF3g4?si=fixture 复制打开",
    "看看这个https://youtu.be/aB1cD2eF3g4，很好",
    "https://youtu.be/aB1cD2eF3g4。",
    "https://youtu.be/aB1cD2eF3g4复制打开",
    "[标题](https://youtu.be/aB1cD2eF3g4)",
    "「https://youtu.be/aB1cD2eF3g4」",
    "原文 https://example.com/a 视频 https://youtu.be/aB1cD2eF3g4",
  ]) assert.equal(isYoutubeVideoUrl(url), true, url);
});

test("wrong hosts and malformed IDs do not enable the link form", () => {
  for (const url of [
    "https://vimeo.com/123456",
    "看看这个 https://vimeo.com/123456",
    "https://youtube.com.evil.test/shorts/aB1cD2eF3g4",
    "https://evil.test/?url=https://youtube.com/shorts/aB1cD2eF3g4",
    "https://youtube.com@evil.test/shorts/aB1cD2eF3g4",
    "https://youtube.com/shorts/aB1cD2eF3g",
    "https://youtube.com/shorts/aB1cD2eF3g4x",
    "https://youtube.com/shorts/aB1cD2eF3g4/extra",
    "https://youtube.com/shorts/",
    "https://www.youtube.com/playlist?list=aB1cD2eF3g4",
    "http://127.0.0.1:8766/a?x=youtube.com/watch?v=aB1cD2eF3g4",
    "",
  ]) assert.equal(isYoutubeVideoUrl(url), false, url);
});
