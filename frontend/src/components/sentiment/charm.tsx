import { useId, type ReactNode } from "react";

import styles from "./sentiment.module.css";

const { paper: P, rib: R, cap: C, arm: A, cord } = styles;
/** 绕花心 (32, 44) 转一圈。 */
const ring = (n: number, draw: ReactNode, offset = 0) =>
  Array.from({ length: n }, (_, i) => <g key={i} transform={`rotate(${offset + (i * 360) / n} 32 44)`}>{draw}</g>);
const flip = (draw: ReactNode) => <>{draw}<g transform="matrix(-1 0 0 1 64 0)">{draw}</g></>;
const tassel = (y: number) => <path d={`M27 ${y}v11M32 ${y}v14M37 ${y}v11`} className={cord} />;

type Charm = {
  /** 接在“哪”后面：哪【盏灯笼】就亮 */
  call: string;
  /** 吊线接到哪个高度 */
  top: number;
  art: ReactNode;
  band: keyof typeof BANDS;
};

const grain = (y: number) => flip(<ellipse cx="42" cy={y} rx="5.5" ry="9.5" transform={`rotate(32 42 ${y})`} className={P} />);
const lotus = (deg: number) => <path d="M32 66C20 52 22 32 32 20C42 32 44 52 32 66Z" transform={`rotate(${deg} 32 66)`} className={P} />;

const CHARMS: Record<string, Charm> = {
  立春: { call: "朵迎春花", top: 18, band: "branch", art: <>{ring(6, <path d="M32 44C23 36 24 22 32 17C40 22 41 36 32 44Z" className={P} />)}{ring(6, <path d="M32 38V27" className={R} />)}<circle cx="32" cy="44" r="5.5" className={C} /></> },
  雨水: { call: "颗雨滴", top: 16, band: "rain", art: <><path d="M32 16C32 16 11 41 11 54A21 21 0 0 0 53 54C53 41 32 16 32 16Z" className={P} /><path d="M19 55A13 13 0 0 0 30 67" className={R} /></> },
  惊蛰: { call: "朵桃花", top: 17, band: "fret", art: <>{ring(5, <path d="M32 44C18 39 17 24 32 16C47 24 46 39 32 44Z" className={P} />)}{ring(5, <path d="M32 40V30" className={R} />)}{ring(5, <circle cx="32" cy="29" r="1.8" className={C} />)}<circle cx="32" cy="44" r="4.5" className={C} /></> },
  春分: { call: "只风筝", top: 14, band: "cloud", art: <><path d="M32 68q-9 6 0 11t0 11" className={R} /><path d="M32 14L55 36L32 68L9 36Z" className={P} /><path d="M32 14V68M9 36H55" className={R} /><path d="M32 79l-8-4v8zM32 79l8-4v8zM32 36l-9-9h18z" className={C} /></> },
  清明: { call: "片新茶", top: 16, band: "rain", art: <><path d="M32 60V84" className={cord} />{flip(<><path d="M32 72C50 70 58 54 57 38C42 41 32 54 32 72Z" className={P} /><path d="M34 68C38 58 44 50 51 44" className={R} /></>)}<path d="M32 66C23 50 25 29 32 16C39 29 41 50 32 66Z" className={P} /><path d="M32 60V28" className={R} /></> },
  谷雨: { call: "朵牡丹", top: 18, band: "branch", art: <>{ring(8, <circle cx="32" cy="27" r="9.5" className={P} />)}{ring(7, <circle cx="32" cy="34" r="8" className={P} />, 20)}{ring(5, <circle cx="32" cy="39" r="5.5" className={P} />)}<circle cx="32" cy="44" r="4" className={C} /></> },
  立夏: { call: "颗立夏蛋", top: 18, band: "cloud", art: <><path d="M32 20C45 20 52 38 52 50A20 20 0 0 1 12 50C12 38 19 20 32 20Z" className={P} /><path d="M24 23C28 38 40 54 49 60M40 23C36 38 24 54 15 60M16 34C20 50 28 62 38 69M48 34C44 50 36 62 26 69" className={R} /><path d="M27 16h10v6H27zM28 69h8v5h-8z" className={C} />{tassel(74)}</> },
  小满: { call: "支麦穗", top: 14, band: "grain", art: <><path d="M32 60V90M32 26L32 12M44 30L51 14M20 30L13 14" className={cord} />{[64, 53, 42, 31].map((y) => <g key={y}>{grain(y)}</g>)}<ellipse cx="32" cy="24" rx="5.5" ry="10" className={P} /></> },
  芒种: { call: "只粽子", top: 17, band: "grain", art: <><path d="M32 17C39 17 45 26 59 57C62 64 57 69 50 69H14C7 69 2 64 5 57C19 26 25 17 32 17Z" className={P} /><path d="M32 18C30 36 24 54 14 68M32 18C37 32 45 48 58 60M23 48C33 46 42 52 46 69" className={R} /><path d="M12 44C24 52 40 52 52 43L54 46.5C41 56 23 56 10 47.5ZM29 51L23 60L30 57L32 53L35 57L42 60L35 51Z" className={C} />{tassel(69)}</> },
  夏至: { call: "把团扇", top: 14, band: "cloud", art: <><circle cx="32" cy="38" r="24" className={P} /><circle cx="32" cy="38" r="20.5" className={R} /><path d="M20 52C26 48 32 40 34 26" className={R} /><path d="M30 44C20 44 17 38 16 32C24 32 30 36 30 44ZM33 36C43 38 48 32 50 26C41 25 34 28 33 36ZM28 47C36 53 43 51 48 46C41 41 33 41 28 47ZM34 27C29 24 29 20 32 17C37 19 38 23 34 27Z" className={C} /><path d="M30 60h4v18h-4zM27 58h10v4H27z" className={C} />{tassel(78)}</> },
  小暑: { call: "朵荷花", top: 20, band: "wave", art: <>{lotus(-66)}{lotus(66)}{lotus(-36)}{lotus(36)}{lotus(0)}<path d="M32 58V32" className={R} /><path d="M18 67h28l-6 5H24z" className={C} /></> },
  大暑: { call: "块西瓜", top: 28, band: "wave", art: <><path d="M3 28H61A29 29 0 0 1 3 28Z" className={P} /><path d="M9 28A23 23 0 0 0 55 28" className={R} />{[[20, 35], [32, 34], [44, 35], [26, 42], [38, 42]].map(([x, y]) => <ellipse key={`${x}${y}`} cx={x} cy={y} rx="1.700" ry="2.8" className={C} />)}</> },
  立秋: { call: "片秋叶", top: 16, band: "cloud", art: <><path d="M32 62V88" className={cord} /><path d="M32 66C26 72 15 70 11 63C15 60 14 57 5 47C12 47 16 43 14 32C20 36 25 32 32 15C39 32 44 36 50 32C48 43 52 47 59 47C50 57 49 60 53 63C49 70 38 72 32 66Z" className={P} /><path d="M32 66V28M32 56L16 44M32 56L48 44M32 62L20 62M32 62L44 62" className={R} /></> },
  处暑: { call: "串葡萄", top: 14, band: "wave", art: <>{[[13, 36], [26, 36], [38, 36], [51, 36], [19, 47], [32, 47], [45, 47], [26, 58], [38, 58], [32, 69]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="7.5" className={P} />)}<path d="M32 28C24 30 16 27 12 19C22 14 30 18 32 28ZM32 28C38 29 46 26 49 18C40 15 33 19 32 28Z" className={C} /></> },
  白露: { call: "只葫芦", top: 16, band: "dew", art: <><path d="M32 17C42 17 46 27 41 34C39 38 41 40 45 44C56 55 51 74 32 74C13 74 8 55 19 44C23 40 25 38 23 34C18 27 22 17 32 17Z" className={P} /><path d="M18 60C19 65 22 68 27 69" className={R} /><path d="M22 36h20v4.500H22zM29 13h6v6h-6z" className={C} />{tassel(74)}</> },
  秋分: { call: "块月饼", top: 18, band: "cloud", art: <>{ring(12, <circle cx="32" cy="23" r="6" className={P} />)}<circle cx="32" cy="44" r="21" className={P} style={{ stroke: "none" }} /><circle cx="32" cy="44" r="17" className={R} />{ring(6, <path d="M32 42C28 38 28 33 32 31C36 33 36 38 32 42Z" className={R} />)}<circle cx="32" cy="44" r="2.5" className={C} /></> },
  寒露: { call: "朵菊花", top: 16, band: "dew", art: <>{ring(16, <path d="M32 44C27 34 28 20 32 15C36 20 37 34 32 44Z" className={P} />)}{ring(12, <path d="M32 44C28 38 29 29 32 26C35 29 36 38 32 44Z" className={P} />, 11)}<circle cx="32" cy="44" r="5" className={C} /></> },
  霜降: { call: "只柿子", top: 22, band: "branch", art: <><path d="M32 27C51 20 60 32 58 47C56 63 43 70 32 70C21 70 8 63 6 47C4 32 13 20 32 27Z" className={P} /><path d="M13 48C14 55 18 60 24 62" className={R} /><path d="M32 22C27 26 19 23 14 27C20 30 24 30 26 37C29 34 30 33 32 33C34 33 35 34 38 37C40 30 44 30 50 27C45 23 37 26 32 22Z" className={C} /></> },
  立冬: { call: "只饺子", top: 26, band: "fret", art: <><path d="M3 54C6 34 20 25 32 25C44 25 58 34 61 54C52 65 12 65 3 54Z" className={P} /><path d="M9 51C16 42 24 39 32 39C40 39 48 42 55 51M32 39V26M23 40L20 29M41 40L44 29M15 45L10 37M49 45L54 37" className={R} /></> },
  小雪: { call: "片雪花", top: 18, band: "snow", art: <>{ring(6, <path d="M32 44V17M32 25L26 19M32 25L38 19M32 34L25 28M32 34L39 28" className={A} />)}<path d="M32 37L38 40.500V47.500L32 51L26 47.500V40.500Z" className={P} /></> },
  大雪: { call: "个雪人", top: 9, band: "snow", art: <><circle cx="32" cy="62" r="20" className={P} /><circle cx="32" cy="34" r="14" className={P} /><path d="M23 9h18v11H23zM17 20h30v4H17zM19 43h26v6H19zM38 49h6v12h-6z" className={C} /><circle cx="27" cy="32" r="1.8" className={C} /><circle cx="37" cy="32" r="1.8" className={C} /><circle cx="29" cy="60" r="1.8" className={C} /><circle cx="29" cy="69" r="1.8" className={C} /><path d="M27 38Q32 41 37 38" className={R} /></> },
  冬至: { call: "盏灯笼", top: 16, band: "fret", art: <><ellipse cx="32" cy="42" rx="27" ry="24" className={P} /><path d="M32 18v48M20 20.500c-7 13-7 30 0 43M44 20.500c7 13 7 30 0 43" className={R} /><path d="M22 16h20v5H22zM22 63h20v5H22z" className={C} />{tassel(68)}</> },
  小寒: { call: "朵梅花", top: 18, band: "branch", art: <>{ring(5, <circle cx="32" cy="29" r="11.5" className={P} />)}<circle cx="32" cy="44" r="9" className={P} style={{ stroke: "none" }} />{ring(10, <path d="M32 41V32" className={R} />)}{ring(10, <circle cx="32" cy="31" r="1.5" className={C} />)}<circle cx="32" cy="44" r="3" className={C} /></> },
  大寒: { call: "个福字", top: 13, band: "fret", art: <><path d="M32 13L61 42L32 71L3 42Z" className={P} /><path d="M32 19L55 42L32 65L9 42Z" className={R} /><text x="32" y="52" textAnchor="middle" fontSize="28" className={`${C} ${styles.glyph}`}>福</text>{tassel(71)}</> },
};

// 分隔图案，每块 48 x 28，左右相接。
const BANDS = {
  rain: "M10 2L5 12M26 0L18 16M42 4L37 14M16 18L12 26M34 16L29 26M47 19L44 26",
  wave: "M0 11q12-10 24 0t24 0M0 21q12-10 24 0t24 0",
  cloud: "M0 22H9c-6-7 4-13 8-7 2-9 15-8 14 1 6-4 11 3 6 6H48M17 15c4 0 5 5 1 5",
  branch: "M0 16Q12 10 24 16T48 16M10 13C9 7 13 3 18 3 18 9 15 13 10 13M33 19C32 25 36 28 41 27 41 22 38 19 33 19",
  grain: "M0 24H48M8 24Q9 12 4 4M8 24Q12 14 17 9M28 24Q29 12 24 4M28 24Q32 14 37 9M44 24Q44 16 42 11",
  dew: "M0 24H48M10 24Q12 12 22 7M34 24Q33 14 26 10M22 7a2.500 2.500 0 1 0 .1 0M42 13a2 2 0 1 0 .1 0",
  snow: "M12 5V19M6 8.500L18 15.500M18 8.500L6 15.500M34 14V24M29.700 16.500L38.300 21.500M38.300 16.500L29.700 21.500M28 5h.1M44 7h.1M3 24h.1M22 24h.1",
  fret: "M0 24H20V6H6V18H14V12H10M24 24H44V6H30V18H38V12H34M20 24H24M44 24H48",
};

const pick = (term: string) => CHARMS[term] ?? CHARMS.冬至;
export const charmCall = (term: string) => pick(term).call;

/** 挂件：信号出现就亮。形状跟着节气换。 */
export function Hanging({ term, lit }: { term: string; lit: boolean }) {
  const { top, art } = pick(term);
  return (
    <svg viewBox="0 0 64 92" className={lit ? styles.lit : styles.unlit} aria-hidden="true">
      <path d={`M32 0V${top}`} className={cord} />
      {art}
    </svg>
  );
}

function Strip({ band }: { band: keyof typeof BANDS }) {
  const id = useId();
  return (
    <svg className={styles.strip} height="28">
      <pattern id={id} width="48" height="28" patternUnits="userSpaceOnUse"><path d={BANDS[band]} /></pattern>
      <rect width="100%" height="28" fill={`url(#${id})`} />
    </svg>
  );
}

/** 两个部分之间的应季分隔。 */
export function Divider({ term }: { term: string }) {
  const { art, band } = pick(term);
  const mini = <svg viewBox="0 8 64 84" className={styles.unlit}>{art}</svg>;
  return <div className={styles.divider} aria-hidden="true"><Strip band={band} />{mini}{mini}{mini}<Strip band={band} /></div>;
}

/** 地方不够时从最后一个词前面换行，免得一个字单独掉下去。 */
export const title = (name: string) => {
  const tail = /跌超 5%$|小盘股$|..$/.exec(name)?.[0] ?? "";
  return name.includes("，") ? name : <>{name.slice(0, name.length - tail.length)}<wbr />{tail.replace(" ", "\u00a0")}</>;
};

/** 「某某」信号出现。窄屏时只在名字后面、逗号处或最后一个词前面换行。 */
export function Appeared({ name }: { name: string }) {
  return <><span className={styles.named}>「{title(name)}」</span><span className={styles.whole}>信号出现</span></>;
}
