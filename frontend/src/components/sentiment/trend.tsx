"use client";

import { useEffect, useRef, useState } from "react";

import styles from "./sentiment.module.css";

const H = 190;

/** 单条走势，独立纵轴。 */
export function Trend({ day, values, name, note, format }: {
  day: string[]; values: (number | null)[]; name: string; note: string; format: (v: number) => string;
}) {
  const [width, setWidth] = useState(0);
  const [cursor, setCursor] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const empty = values.every((v) => v === null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, [empty]);

  const n = values.length;
  const known = values.flatMap((v, i) => (v === null ? [] : [{ v, i }]));
  const last = known.at(-1);
  const top = known.reduce<{ v: number; i: number } | undefined>((m, p) => (!m || p.v > m.v ? p : m), undefined);
  if (!last || !top) return <figure className={styles.trend}><figcaption><b>{name}</b><span>暂无数据</span></figcaption></figure>;
  const lo = Math.min(...known.map((p) => p.v));
  const x = (i: number) => 5 + (i / Math.max(1, n - 1)) * (width - 10);
  const y = (v: number) => 30 + (1 - (v - lo) / (top.v - lo || 1)) * (H - 62);
  let pen = false;
  const path = values.map((v, i) => {
    if (v === null) { pen = false; return ""; }
    const d = `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    pen = true;
    return d;
  }).join("");
  const at = cursor !== null && values[cursor] !== null ? { i: cursor, v: values[cursor] as number } : last;
  const years = day.flatMap((d, i) => (i > 0 && d.slice(0, 4) !== day[i - 1].slice(0, 4) ? [i] : [])).filter((_, k) => width > 460 || k % 2 === 0);

  return (
    <figure className={styles.trend}>
      <figcaption><b>{name}</b><span>{note}</span></figcaption>
      <p><strong>{format(at.v)}</strong> <span>{day[at.i]}</span></p>
      <div
        ref={box} onPointerLeave={() => setCursor(null)}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          setCursor(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left - 5) / (r.width - 10)) * (n - 1)))));
        }}
      >
        <svg width={width} height={H} role="img" aria-label={`${name}：最新 ${format(last.v)}，最高 ${format(top.v)}（${day[top.i]}）`}>
          <line x1={0} x2={width} y1={H - 26} y2={H - 26} className={styles.axis} />
          <path d={path} className={styles.trendLine} />
          <text x={x(top.i)} y={y(top.v) - 10} textAnchor={x(top.i) > width - 90 ? "end" : x(top.i) < 90 ? "start" : "middle"} className={styles.peak}>最高 {format(top.v)}</text>
          <circle cx={x(at.i)} cy={y(at.v)} r={5} className={styles.dot} />
          {years.map((i) => <text key={i} x={x(i)} y={H - 8} textAnchor={x(i) > width - 34 ? "end" : "start"} className={styles.tickLight}>{day[i].slice(0, 4)}</text>)}
        </svg>
      </div>
    </figure>
  );
}
