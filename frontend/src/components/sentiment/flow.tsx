"use client";

import { useEffect, useRef, useState } from "react";

import styles from "./sentiment.module.css";

const TOP = 96, GAP = 26, LOW = 118, FOOT = 26, H = TOP + GAP + LOW + FOOT + 14;

type Series = (number | null)[];

/** 上面是大盘，下面是要看的指标，共用一条时间轴。bands 给出时，下图按固定的 0 到 100 画，并标出两头；notes 是要画竖线的日子。 */
export function Flow({ day, market, values, name, format, bands, notes = [] }: {
  day: string[]; market: Series; values: Series; name: string; format: (v: number) => string; bands?: { cold: number; hot: number }; notes?: string[];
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

  const n = day.length, base = TOP + GAP + LOW;
  const x = (i: number) => 4 + (i / Math.max(1, n - 1)) * (width - 8);
  const range = (list: Series): [number, number] => {
    const known = list.filter((v): v is number => v !== null);
    return known.length ? [Math.min(...known), Math.max(...known)] : [0, 1];
  };
  const [mLo, mHi] = range(market), [lo, hi] = bands ? [0, 100] : [0, range(values)[1] * 1.04];
  const my = (v: number) => 20 + (1 - (v - mLo) / (mHi - mLo || 1)) * (TOP - 24);
  const y = (v: number) => TOP + GAP + (1 - (v - lo) / (hi - lo || 1)) * LOW;
  const line = (list: Series, at: (v: number) => number) => {
    let d = "";
    list.forEach((v, i) => { if (v !== null) d += `${d ? "L" : "M"}${x(i).toFixed(1)},${at(v).toFixed(1)}`; });
    return d;
  };
  const known = values.flatMap((v, i) => (v === null ? [] : [i]));
  const first = known[0], last = known.at(-1);
  if (first === undefined || last === undefined) return <p className={styles.soft}>暂无数据</p>;
  const near = (i: number) => known.reduce((a, b) => (Math.abs(b - i) < Math.abs(a - i) ? b : a));
  const at = cursor === null ? last : near(cursor), value = values[at] as number, price = market[at];
  const years = day.flatMap((d, i) => (i === 0 || d.slice(0, 4) !== day[i - 1].slice(0, 4) ? [i] : [])).filter((_, k) => width > 460 || k % 2 === 0);
  const told = (i: number) => `${day[i]}　${name} ${format(values[i] as number)}`;

  return (
    <div
      ref={box} className={styles.plot} tabIndex={0} role="group" aria-label={`${name}和大盘的走势，可用左右方向键逐日查看`}
      onPointerDown={(e) => move(e)} onPointerMove={(e) => move(e)}
      onPointerLeave={(e) => e.pointerType === "mouse" && setCursor(null)} onBlur={() => { setCursor(null); setSpoken(""); }}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const i = near(Math.max(first, Math.min(last, at + (e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 20 : 1))));
        setCursor(i);
        setSpoken(told(i));
      }}
    >
      <p className={styles.reading}>{cursor === null ? `最新：${told(at)}` : told(at)}</p>
      <span className={styles.srOnly} aria-live="polite">{spoken}</span>
      {width > 0 && (
        <svg width={width} height={H} role="img" aria-label={`2019 年以来大盘和${name}的走势，最新 ${format(values[last] as number)}`}>
          {years.map((i) => <line key={i} x1={x(i)} x2={x(i)} y1={14} y2={base} className={styles.year} />)}
          <text x={4} y={11} className={styles.tick}>大盘</text>
          <path d={line(market, my)} className={styles.backLine} />
          <text x={4} y={TOP + GAP - 7} className={styles.tick}>{name}</text>
          {bands && <rect x={0} width={width} y={y(100)} height={y(bands.hot) - y(100)} className={styles.hotBand} />}
          {bands && <rect x={0} width={width} y={y(bands.cold)} height={y(0) - y(bands.cold)} className={styles.coldBand} />}
          {!bands && <path d={`${line(values, y)}L${x(last).toFixed(1)},${base}L${x(first).toFixed(1)},${base}Z`} className={styles.area} />}
          <path d={line(values, y)} className={styles.trendLine} />
          <line x1={0} x2={width} y1={base} y2={base} className={styles.axis} />
          {notes.filter((d) => day.includes(d)).map((d) => <line key={d} x1={x(day.indexOf(d))} x2={x(day.indexOf(d))} y1={TOP + GAP} y2={base} className={styles.note} />)}
          {cursor !== null && <line x1={x(at)} x2={x(at)} y1={14} y2={base} className={styles.hair} />}
          {price !== null && <circle cx={x(at)} cy={my(price)} r={4} className={styles.marketDot} />}
          <circle cx={x(at)} cy={y(value)} r={5} className={styles.dot} />
          {years.map((i) => <text key={i} x={x(i)} y={base + 18} textAnchor={x(i) > width - 34 ? "end" : "start"} className={styles.tick}>{day[i].slice(0, 4)}</text>)}
        </svg>
      )}
    </div>
  );

  function move(e: React.PointerEvent<HTMLDivElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    setCursor(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left - 4) / (r.width - 8)) * (n - 1)))));
  }
}
