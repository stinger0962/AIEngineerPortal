/** 二十四节气：现在是哪个、配什么颜色。颜色只跟日期走，和行情无关。 */

type Row = [name: string, sky: [string, string, string], accent: string, dark: boolean];

// 从春分（太阳黄经 0 度）起，每 15 度一个。sky 是首屏从上到下的底色。
const ROWS: Row[] = [
  ["春分", ["#cbe4f7", "#e6e8fb", "#ffdce9"], "#5646a6", false],
  ["清明", ["#cbe3e0", "#e0eee9", "#eff1da"], "#1d6462", false],
  ["谷雨", ["#54205f", "#83327a", "#a8437a"], "#842f78", true],
  ["立夏", ["#b9e3f5", "#d6f0ee", "#fff0b5"], "#0c6282", false],
  ["小满", ["#f8e5a2", "#fbeecb", "#e0ecca"], "#735506", false],
  ["芒种", ["#4f3809", "#75500d", "#8a6016"], "#75500d", true],
  ["夏至", ["#063b88", "#0a5aab", "#1069ab"], "#0b4f9f", true],
  ["小暑", ["#ffd0e0", "#ffe7ee", "#d3eee5"], "#a02a63", false],
  ["大暑", ["#05384c", "#095d70", "#0c7379"], "#095d70", true],
  ["立秋", ["#dce7f3", "#f7ebd4", "#ffd7a0"], "#8a4a08", false],
  ["处暑", ["#2a285c", "#643b76", "#97495f"], "#59388a", true],
  ["白露", ["#d6e4ec", "#ebf2f4", "#dde4f2"], "#3b5674", false],
  ["秋分", ["#ffe08f", "#fff0c9", "#f6dde5"], "#785207", false],
  ["寒露", ["#3a2846", "#653f55", "#85563c"], "#74415f", true],
  ["霜降", ["#54210f", "#833a13", "#9a4c17"], "#8a3c11", true],
  ["立冬", ["#202d47", "#394b6c", "#566686"], "#394b6c", true],
  ["小雪", ["#dbe3f5", "#eceffa", "#f7e7eb"], "#465093", false],
  ["大雪", ["#c3daf0", "#e0ecf7", "#f4f7fb"], "#29598c", false],
  ["冬至", ["#1b1650", "#43257a", "#86387e"], "#5a2b91", true],
  ["小寒", ["#11264a", "#2d3d76", "#73457f"], "#323e88", true],
  ["大寒", ["#430f33", "#741d45", "#963a44"], "#821e48", true],
  ["立春", ["#e3efc8", "#f6efbd", "#ffe2ba"], "#5d6612", false],
  ["雨水", ["#c7dae6", "#dde8ee", "#e8e2f0"], "#39597a", false],
  ["惊蛰", ["#ffd6de", "#ffe6dc", "#f5ebca"], "#a3325a", false],
];

/** 每个节气一对颜色：顶用当季的暖色，底用当季的冷色。白底上当文字用，对比度都在 4.5 以上。 */
const SIDES: Record<string, [peak: string, trough: string]> = {
  春分: ["#b04a12", "#2f62b5"], 清明: ["#9a5a00", "#1c6f86"], 谷雨: ["#b0470f", "#2a6a9c"],
  立夏: ["#a85200", "#0c66a0"], 小满: ["#a04f00", "#2c6b8f"], 芒种: ["#a34c00", "#22688c"],
  夏至: ["#b34700", "#0b57b0"], 小暑: ["#b3421c", "#1a6e92"], 大暑: ["#ad4a00", "#096a86"],
  立秋: ["#a84400", "#2f66a3"], 处暑: ["#a94b12", "#3d5fb8"], 白露: ["#995200", "#33689c"],
  秋分: ["#a65000", "#37659a"], 寒露: ["#a14a14", "#3a64a6"], 霜降: ["#a8430c", "#2e6796"],
  立冬: ["#a04d10", "#355f9e"], 小雪: ["#a5491a", "#3460b8"], 大雪: ["#a14a0a", "#1f64a8"],
  冬至: ["#b04a00", "#2461b8"], 小寒: ["#a8480f", "#1c66b4"], 大寒: ["#b0440e", "#2a63a8"],
  立春: ["#a35200", "#1f6c94"], 雨水: ["#a04d08", "#25669a"], 惊蛰: ["#ab4a0a", "#2b64ae"],
};

/** 蓝绿底上，珊瑚色的光会发灰，改用玫红。 */
const COOL_SKY = ["夏至", "大暑", "立冬", "小寒"];
/** 深色节气的卡片垫多深的底色。底色越浅渐变透得越多，但字要看得清，几个偏亮的节气得垫厚些。 */
const BACKING: Record<string, number> = { 冬至: 0.38, 芒种: 0.56, 夏至: 0.56, 大暑: 0.56 };

const DAY = 86_400_000;
const RAD = Math.PI / 180;

/** 太阳视黄经（度），误差约 0.01 度，也就是十几分钟。 */
function longitude(ms: number): number {
  const t = (ms / DAY - 10_957.5 + 69 / 86_400) / 36_525; // 从 2000-01-01 12:00 起的儒略世纪
  const m = (357.52911 + 35_999.05029 * t) * RAD;
  const center = (1.914602 - 0.004817 * t) * Math.sin(m) + 0.019993 * Math.sin(2 * m) + 0.000289 * Math.sin(3 * m);
  const lon = 280.46646 + 36_000.76983 * t + center - 0.00569 - 0.00478 * Math.sin((125.04 - 1934.136 * t) * RAD);
  return ((lon % 360) + 360) % 360;
}

const beijingDay = (ms: number) => Math.floor((ms + 8 * 3_600_000) / DAY);
/** 当天之内交节，整天都算新节气。 */
const termOn = (day: number) => Math.floor(longitude((day + 1) * DAY - 8 * 3_600_000) / 15);

export type Season = { name: string; next: string; nextDay: string };

export function seasonAt(ms: number): Season {
  let day = beijingDay(ms);
  const now = termOn(day);
  while (termOn(day) === now) day++;
  const d = new Date(day * DAY);
  return { name: ROWS[now][0], next: ROWS[termOn(day)][0], nextDay: `${d.getUTCMonth() + 1} 月 ${d.getUTCDate()} 日` };
}

const rgb = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const mix = (a: string, b: string, t: number) => {
  const to = rgb(b);
  return `#${rgb(a).map((v, i) => Math.round(v * (1 - t) + to[i] * t).toString(16).padStart(2, "0")).join("")}`;
};

const glass = (h: string, alpha: number) => `rgba(${rgb(h).join(", ")}, ${alpha})`;

/** 一层从左边透进来的光，往右慢慢淡掉，底下垫一层当季的底色。 */
const light = (h: string, from: number, base: string) => `linear-gradient(100deg, ${glass(h, from)} 0%, ${glass(h, from * 0.45)} 38%, ${glass(h, from * 0.12)} 100%), ${base}`;

/** 展开的卡片顶上一层亮，往下淡掉，提示这里开始是一个新信号。 */
const sheen = (h: string, from: number) => `linear-gradient(180deg, ${glass(h, from)}, ${glass(h, 0)})`;
/** 停在屏幕顶上的那条，和卡片同一个走向，但不透明。 */
const strip = (h: string, base: string, from: number) => `linear-gradient(100deg, ${mix(base, h, from)}, ${mix(base, h, from * 0.25)})`;

/** 整页的颜色变量，挂在最外层。渐变铺满一屏并固定不动，滚到哪里都看得到完整的过渡。深色节气配浅字，浅色节气配深字。 */
export function palette(name: string): Record<string, string> {
  const [, [top, mid, end], accent, dark] = ROWS.find((r) => r[0] === name) ?? ROWS[0];
  const [peak, trough] = SIDES[name] ?? SIDES.春分;
  const W = "#ffffff", K = "#000000";
  const warm = mix(mix(peak, "#ffb14a", 0.75), W, 0.48), cool = mix(mix(trough, "#5ab8ff", 0.75), W, 0.6);
  // 卡片上透的光：顶偏珊瑚红，底偏天蓝，叠在各种底色上都不发灰
  const glowP = COOL_SKY.includes(name) ? "#ff3d7f" : mix(warm, "#ff5d6c", 0.62), backing = glass(top, BACKING[name] ?? 0.46), glowT = mix(cool, "#3f9dff", 0.5);
  const shared = { "--sky": `linear-gradient(180deg, ${top} 0%, ${mid} 48%, ${end} 100%)`, "--sky-mid": mid,
    "--sky-loop": `linear-gradient(180deg, ${top} 0%, ${mid} 24%, ${end} 50%, ${mid} 76%, ${top} 100%)` };
  return dark ? {
    ...shared,
    "--ink": W, "--soft": mix(end, W, 0.86), "--link": "#ffeaa3", "--line": glass(W, 0.2), "--track": glass(W, 0.24),
    "--panel": glass(top, 0.42), "--pick": glass(top, 0.45), "--peak-card": light(glowP, 0.24, backing), "--trough-card": light(glowT, 0.24, backing),
    "--peak-head": strip(glowP, top, 0.24), "--trough-head": strip(glowT, top, 0.2), "--strip-shadow": "0 10px 24px -14px rgba(0, 0, 0, 0.55)",
    "--peak-edge": glass(warm, 0.32), "--trough-edge": glass(cool, 0.32), "--peak-sheen": sheen(warm, 0.08), "--trough-sheen": sheen(cool, 0.08),
    "--peak": warm, "--trough": cool, "--on-side": top,
    "--red": "#ff8a7a", "--green": "#4fd0a5", "--market": mix(end, W, 0.62), "--ring": mix(mid, K, 0.35),
    "--motif": mix(mid, W, 0.5), "--charm": mix(top, mid, 0.6),
    "--lit": "#ffd45c", "--lit-line": "#b8500f", "--glow": "#ffc64d",
    "--trough-lit": "#8fd8ff", "--trough-lit-line": "#0f4f8f", "--trough-glow": "#6ec6ff",
  } : {
    ...shared,
    "--ink": mix(accent, "#0c1020", 0.72), "--soft": mix(accent, "#1a2030", 0.6), "--link": mix(accent, K, 0.12),
    "--line": glass(mix(accent, "#0c1020", 0.5), 0.2), "--track": glass(mix(accent, "#0c1020", 0.5), 0.18),
    "--panel": glass(W, 0.6), "--pick": glass(W, 0.6), "--peak-card": light(mix(peak, "#ffa24a", 0.75), 0.3, glass(W, 0.66)), "--trough-card": light(mix(trough, "#4aa8ff", 0.75), 0.3, glass(W, 0.66)),
    "--peak-head": strip(mix(peak, "#ffa24a", 0.75), mix(top, W, 0.66), 0.3), "--trough-head": strip(mix(trough, "#4aa8ff", 0.75), mix(top, W, 0.66), 0.3), "--strip-shadow": "0 10px 24px -14px rgba(20, 24, 40, 0.25)",
    "--peak-edge": glass(peak, 0.26), "--trough-edge": glass(trough, 0.26), "--peak-sheen": sheen(W, 0.5), "--trough-sheen": sheen(W, 0.5),
    "--peak": mix(peak, K, 0.15), "--trough": mix(trough, K, 0.15), "--on-side": W,
    "--red": "#c42a1f", "--green": "#077052", "--market": mix(accent, "#5c6f7c", 0.7), "--ring": W,
    "--motif": mix(accent, W, 0.35), "--charm": W,
    "--lit": "#ffa52e", "--lit-line": "#a84300", "--glow": "#ff8a1e",
    "--trough-lit": "#5fb8f0", "--trough-lit-line": "#0b4a80", "--trough-glow": "#2f95de",
  };
}
