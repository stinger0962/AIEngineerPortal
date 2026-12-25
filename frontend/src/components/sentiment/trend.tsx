"use client";

import { useEffect, useRef, useState } from "react";

import type { Firing, Signal } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

export const month = (day: string) => `${day.slice(0, 4)} 年 ${Number(day.slice(5, 7))} 月`;
export const monthDay = (d: string) => `${Number(d.slice(5, 7))} 月 ${Number(d.slice(8))} 日`;
export const date = (d: string) => `${d.slice(0, 4)} 年 ${monthDay(d)}`;
/** 大盘先走反、再掉头的经过。 */
export const told = (f: Firing, leans: "up" | "down") =>
  f.swing === null ? "还不满三个月" : `${f.early ? `先${leans === "down" ? "涨" : "跌"} ${f.early}%，再` : ""}从${leans === "down" ? "高点回撤" : "低点反弹"} ${f.swing}%`;

const tint = (f: Firing, leans: "up" | "down") => (!f.hit ? styles.wait : leans === "down" ? styles.fall : styles.rise);
const Dot = ({ at, tone }: { at?: boolean; tone?: string }) => (
  <svg width={15} height={15} className={`${styles.key} ${tone ?? ""}`} aria-hidden="true"><circle cx={7.5} cy={7.5} r={at ? 6 : 4.5} className={at ? styles.marketDot : styles.start} /></svg>
);

/** 图上三个点各是什么，直接画进这句话里。小点是那段回撤（或反弹）的起止，不一定是三个月里的最高最低点，所以不写高点、低点。只在分句之间换行。 */
export function Told({ firing: f, leans }: { firing: Firing; leans: "up" | "down" }) {
  const [first, then] = leans === "down" ? ["涨", "跌"] : ["跌", "涨"], dot = <Dot tone={tint(f, leans)} />;
  return (
    <>
      <span className={styles.clause}><Dot at /><b>{date(f.day)}出现</b>，</span>
      {f.swing === null ? <span className={styles.clause}>还不满三个月。</span>
        : f.early ? <><span className={styles.clause}>次日起先{first} {f.early}% 到{dot}，</span><span className={styles.clause}>再{then} {f.swing}% 到{dot}。</span></>
          : <span className={styles.clause}>从次日{dot}{then} {f.swing}% 到{dot}。</span>}
    </>
  );
}

const ahead = (leans: "up" | "down") => (leans === "down" ? "大盘往往先涨一段才跌" : "大盘往往先跌一段才涨");
/** 偏早的信号要让读者一眼看到。 */
export const Early = ({ s }: { s: Signal }) => (s.temper?.leads ? <p className={styles.early}><b>偏早</b>{ahead(s.leans)}</p> : null);

const BEFORE = 90, AFTER = 100;

/** 信号出现前后的大盘，加粗的是之后三个月，两个小点之间就是算进结果的那段回撤（或反弹）。命中的回撤绿、反弹红，落空的灰。 */
export function Trend({ day: days, all, firing: f, leans, label, height: H }: {
  day: string[]; all: (number | null)[]; firing: Firing; leans: "up" | "down"; label: string; height: number;
}) {
  const [width, setWidth] = useState(0);
  const [cursor, setCursor] = useState<number | null>(null);
  const [spoken, setSpoken] = useState(""); // 只在键盘移动时播报
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const start = days.indexOf(f.day), first = Math.max(0, start - BEFORE);
  const day = days.slice(first, start + AFTER), values = all.slice(first, start + AFTER), n = day.length;
  const known = values.filter((v): v is number => v !== null);
  if (start < 0 || !known.length) return null;
  const lo = Math.min(...known), hi = Math.max(...known), down = leans === "down";
  const x = (i: number) => 6 + (i / Math.max(1, n - 1)) * (width - 12);
  const y = (v: number) => 34 + (1 - (v - lo) / (hi - lo || 1)) * (H - 90);
  const line = (from: number, to: number) => {
    let d = "";
    for (let i = from; i <= to; i++) { const v = values[i]; if (v !== null) d += `${d ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; }
    return d;
  };

  const from = start - first, found = f.end ? day.indexOf(f.end) : -1;
  const next = Math.min(from + 1, n - 1), to = found < 0 ? Math.min(n - 1, from + 61) : found; // 涨跌从第二天收盘算起
  // 三个月里最大的一段回撤（见底信号是反弹）从哪天到哪天
  let turn = next, far = next, best = 0, mark = next;
  for (let i = next; i <= to; i++) {
    const v = values[i], m = values[mark];
    if (v === null) continue;
    if (m === null || (down ? v > m : v < m)) { mark = i; continue; }
    if (Math.abs(v / m - 1) > best) { best = Math.abs(v / m - 1); turn = mark; far = i; }
  }
  const ends = f.swing !== null && best > 0 ? [turn, far] : [];
  const tone = tint(f, leans);

  // 一月写年份，其余写月份；放不下就隔几个标，先保住年份。一月只有十来个交易日时，二月会挤到年份上，去掉二月
  const months = day.flatMap((d, i) => (i > 0 && d.slice(0, 7) !== day[i - 1].slice(0, 7) ? [i] : []));
  const january = Math.max(0, months.findIndex((i) => day[i].slice(5, 7) === "01")), step = Math.max(1, Math.ceil((months.length * 56) / Math.max(1, width)));
  const ticks = months.map((i) => ({ i, text: day[i].slice(5, 7) === "01" ? `${day[i].slice(0, 4)} 年` : `${Number(day[i].slice(5, 7))} 月` }))
    .filter(({ i, text }, k) => (k - january) % step === 0 && x(i) + text.length * 9 < width)
    .filter(({ i }, k, list) => k === 0 || !list[k - 1].text.endsWith("年") || x(i) - x(list[k - 1].i) > 54);

  const at = cursor === null ? null : Math.min(cursor, n - 1), shown = at === null ? null : values[at];
  const move = (i: number) => Math.max(0, Math.min(n - 1, i));
  return (
    <div
      ref={box} className={styles.plot} style={{ minHeight: H }} tabIndex={0} role="group" aria-label={`${label}，可用左右方向键逐日查看`}
      onPointerLeave={() => setCursor(null)} onBlur={() => { setCursor(null); setSpoken(""); }}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const i = move((at ?? n - 1) + (e.key === "ArrowLeft" ? -1 : 1)), v = values[i];
        setCursor(i);
        setSpoken(`${day[i]}，${v === null ? "暂无" : v.toFixed(0)}`);
      }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        setCursor(move(Math.round(((e.clientX - r.left - 6) / (r.width - 12)) * (n - 1))));
      }}
    >
      <span className={styles.srOnly} aria-live="polite">{spoken}</span>
      {width > 0 && (
        <svg width={width} height={H} role="img" aria-label={`${label}，${month(day[0])}到${month(day[n - 1])}`}>
          <line x1={0} x2={width} y1={H - 26} y2={H - 26} className={styles.axis} />
          <path d={line(0, n - 1)} className={styles.backLine} />
          <g className={tone}>
            <path d={line(next, to)} className={styles.span} />
            {/* 大圆点夹在粗线和小圆点之间，次日就掉头的那几次才不会盖住小圆点 */}
            {values[from] !== null && <circle cx={x(from)} cy={y(values[from] as number)} r={6} className={styles.marketDot} />}
            {ends.map((i) => <circle key={i} cx={x(i)} cy={y(values[i] as number)} r={4} className={styles.start} />)}
            {ends.length > 0 && (
              <text x={Math.min(width - 28, Math.max(28, x(far)))} y={y(values[far] as number) + (down ? 21 : -12)} textAnchor="middle" className={styles.spanText}>{down ? "−" : "+"}{f.swing}%</text>
            )}
          </g>
          {at !== null && shown !== null && (
            <>
              <line x1={x(at)} x2={x(at)} y1={20} y2={H - 26} className={styles.hair} />
              <circle cx={x(at)} cy={y(shown)} r={5} className={styles.dot} />
              <text x={x(at)} y={14} textAnchor={x(at) > width - 110 ? "end" : x(at) < 110 ? "start" : "middle"} className={styles.peakText}>{day[at]}　{shown.toFixed(0)}</text>
            </>
          )}
          {ticks.map(({ i, text }) => <text key={i} x={x(i)} y={H - 7} className={styles.tick}>{text}</text>)}
        </svg>
      )}
    </div>
  );
}
