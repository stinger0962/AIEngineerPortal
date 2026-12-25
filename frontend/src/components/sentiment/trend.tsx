"use client";

import { useEffect, useRef, useState } from "react";

import type { Firing } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

export const pct = (v: number) => `${Math.abs(v)}%`;
export const month = (day: string) => `${day.slice(0, 4)} 年 ${Number(day.slice(5, 7))} 月`;
/** 大盘先走反、再掉头的经过。 */
export const told = (f: Firing, leans: "up" | "down") =>
  f.swing === null ? "还没满三个月" : `${f.early ? `先${leans === "down" ? "涨" : "跌"} ${f.early}%，再` : "马上掉头，"}从${leans === "down" ? "高点回撤" : "低点反弹"} ${f.swing}%`;

export const tone = (f: { hit: boolean | null; leans: "up" | "down" }) => (!f.hit ? styles.wait : f.leans === "up" ? styles.rise : styles.fall);
export type Mark = Firing & { leans: "up" | "down" };

/** 单条走势，独立纵轴。传入 marks 时，把每次信号出现后的三个月描粗：应验的大回撤绿、大反弹红，没应验的灰。 */
export function Trend({ day, values, label, format, marks, height: H = 190 }: {
  day: string[]; values: (number | null)[]; label: string; format: (v: number) => string; marks?: Mark[]; height?: number;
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

  const n = values.length;
  const known = values.flatMap((v, i) => (v === null ? [] : [{ v, i }]));
  const last = known.at(-1);
  if (!last) return <p className={styles.soft}>暂无数据</p>;
  const lo = Math.min(...known.map((p) => p.v)), hi = Math.max(...known.map((p) => p.v));
  const x = (i: number) => 6 + (i / Math.max(1, n - 1)) * (width - 12);
  const y = (v: number) => 34 + (1 - (v - lo) / (hi - lo || 1)) * (H - 84);
  const line = (from: number, to: number) => {
    let d = "";
    for (let i = from; i <= to; i++) { const v = values[i]; if (v !== null) d += `${d ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; }
    return d;
  };
  const at = cursor !== null && values[cursor] !== null ? { i: cursor, v: values[cursor] as number } : last;
  const years = day.flatMap((d, i) => (i > 0 && d.slice(0, 4) !== day[i - 1].slice(0, 4) ? [i] : [])).filter((_, k) => width > 460 || k % 2 === 0);

  const edge = [-Infinity, -Infinity]; // 线上方、线下方上一个标签的右边界；都放不下就不标，下面的列表里有全部数字
  const spans = (marks ?? []).flatMap((f) => {
    const from = day.indexOf(f.day);
    if (from < 0) return [];
    const found = f.end ? day.indexOf(f.end) : -1;
    const to = found < 0 ? Math.min(n - 1, from + 61) : found;
    const next = Math.min(from + 1, to); // 涨跌从第二天收盘算起
    const text = f.swing === null ? "等结果" : `${f.leans === "up" ? "+" : "−"}${f.swing}%`;
    const half = text.length * 4 + 4, mid = Math.min(width - half, Math.max(half, (x(from) + x(to)) / 2));
    const side = edge.findIndex((e) => mid - half > e);
    if (side >= 0) edge[side] = mid + half;
    const seen = values.slice(from, to + 1).filter((v): v is number => v !== null);
    const textY = side === 1 ? y(Math.min(...seen, hi)) + 22 : y(Math.max(...seen, lo)) - 11;
    return [{ f, from, to, text, mid, side, textY, next }];
  });

  return (
    <div
      ref={box} className={styles.plot} tabIndex={0} role="group" aria-label={`${label}走势图，可用左右方向键逐日查看`}
      onPointerLeave={() => setCursor(null)} onBlur={() => { setCursor(null); setSpoken(""); }}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const i = Math.max(0, Math.min(n - 1, (cursor ?? last.i) + (e.key === "ArrowLeft" ? -1 : 1)));
        setCursor(i);
        setSpoken(`${day[i]}，${values[i] === null ? "暂无" : format(values[i] as number)}`);
      }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        setCursor(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left - 6) / (r.width - 12)) * (n - 1)))));
      }}
    >
      <span className={styles.srOnly} aria-live="polite">{spoken}</span>
      {width > 0 && (
        <svg width={width} height={H} role="img" aria-label={`${label}走势，${month(day[0])}到${month(day[n - 1])}，最新 ${format(last.v)}`}>
          <line x1={0} x2={width} y1={H - 26} y2={H - 26} className={styles.axis} />
          <path d={line(0, n - 1)} className={marks ? styles.backLine : styles.trendLine} />
          {spans.map(({ f, from, next, to, text, mid, side, textY }) => (
            <g key={f.day} className={tone(f)}>
              <path d={line(next, to)} className={styles.span} />
              {values[from] !== null && <circle cx={x(from)} cy={y(values[from] as number)} r={5} className={styles.start} />}
              {side >= 0 && <text x={mid} y={textY} textAnchor="middle" className={styles.spanText}>{text}</text>}
            </g>
          ))}
          {cursor !== null && <line x1={x(at.i)} x2={x(at.i)} y1={20} y2={H - 26} className={styles.hair} />}
          {(!marks || cursor !== null) && <circle cx={x(at.i)} cy={y(at.v)} r={5} className={styles.dot} />}
          {cursor !== null && (
            <text x={x(at.i)} y={14} textAnchor={x(at.i) > width - 110 ? "end" : x(at.i) < 110 ? "start" : "middle"} className={styles.peak}>{day[at.i]}　{format(at.v)}</text>
          )}
          {years.map((i) => <text key={i} x={x(i)} y={H - 7} textAnchor={x(i) > width - 34 ? "end" : "start"} className={styles.tick}>{day[i].slice(0, 4)}</text>)}
        </svg>
      )}
    </div>
  );
}
