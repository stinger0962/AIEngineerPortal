"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import type { Firing, Signal, Snapshot } from "@/lib/sentiment/api";
import { month, told } from "./trend";
import styles from "./sentiment.module.css";

const SINCE = "2019-01-01", BIG = 10;
export const recent = (s: Signal) => s.firings.filter((f) => f.day >= SINCE);
const verdict = (f: Firing) => (f.hit === null ? "等结果" : f.hit ? "应验了" : "没应验");

/** 每次一行：先走反多少，后来走对多少，过了 10% 那条线才算应验。 */
export function Past({ signal: s }: { signal: Signal }) {
  const down = s.leans === "down", events = [...recent(s)].reverse();
  const top = Math.max(15, ...events.flatMap((f) => [f.early ?? 0, f.swing ?? 0]));
  const width = (v: number | null) => ({ width: `${((v ?? 0) / top) * 100}%` });
  return (
    <div className={styles.pastList}>
      <p className={styles.pastHead} aria-hidden="true">
        <span>哪次</span><span>先{down ? "涨" : "跌"}了多少</span><span>后来从{down ? "高点跌" : "低点涨"}了多少（虚线是 10%）</span><span />
      </p>
      <ol>
        {events.map((f) => (
          <li key={f.day}>
            <Link prefetch={false} href={`/sentiment/record/${s.id}-${f.day}`}>{month(f.day)}</Link>
            {f.hit === null ? <span className={styles.pastWait}>还没满三个月</span> : (
              <>
                <span className={styles.pastBar}><i className={down ? styles.upBar : styles.downBar} style={width(f.early)} /><b><span className={styles.srOnly}>先{down ? "涨" : "跌"}</span>{f.early}%</b></span>
                <span className={`${styles.pastBar} ${styles.goal}`} style={{ "--goal": BIG / top } as React.CSSProperties}>
                  <i className={down ? styles.downBar : styles.upBar} style={width(f.swing)} /><b><span className={styles.srOnly}>后来{down ? "跌" : "涨"}</span>{f.swing}%</b>
                </span>
              </>
            )}
            <span className={!f.hit ? styles.wait : down ? styles.peakInk : styles.troughInk}>{verdict(f)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

const H = 270;

/** 一条大盘线，加上每次出现的那一天。实心是应验了，空心是没应验。 */
export function Where({ data, signal: s }: { data: Snapshot; signal: Signal }) {
  const down = s.leans === "down", { day, all } = data.history, events = recent(s).filter((f) => day.includes(f.day));
  const [width, setWidth] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const known = all.filter((v): v is number => v !== null), lo = Math.min(...known), hi = Math.max(...known);
  const x = (i: number) => 8 + (i / Math.max(1, day.length - 1)) * (width - 16);
  const y = (v: number) => 16 + (1 - (v - lo) / (hi - lo || 1)) * (H - 66);
  const line = all.map((v, i) => (v === null ? "" : `${x(i).toFixed(1)},${y(v).toFixed(1)}`)).filter(Boolean).join(" ");
  const years = day.flatMap((d, i) => (i === 0 || d.slice(0, 4) !== day[i - 1].slice(0, 4) ? [i] : [])).filter((_, k) => width > 560 || k % 2 === 0);
  const chosen = events.find((f) => f.day === picked);
  function point(e: React.PointerEvent<HTMLDivElement>) {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    const near = events.map((f) => ({ f, gap: Math.abs(x(day.indexOf(f.day)) - px) })).sort((a, b) => a.gap - b.gap)[0];
    setPicked(near && near.gap < 40 ? near.f.day : null);
  }
  return (
    <figure className={styles.where}>
      <div ref={box} className={styles.plot} onPointerDown={point} onPointerMove={point} onPointerLeave={(e) => e.pointerType === "mouse" && setPicked(null)}>
        {width > 0 && (
          <svg width={width} height={H} role="img" aria-label={`2019 年以来的大盘走势，标出「${s.name}」出现的 ${events.length} 天，每次的结果见下面的列表`}>
            <line x1={0} x2={width} y1={H - 28} y2={H - 28} className={styles.axis} />
            {years.map((i) => <text key={i} x={Math.min(x(i), width - 32)} y={H - 9} className={styles.tick}>{day[i].slice(0, 4)}</text>)}
            <polyline points={line} className={styles.backLine} />
            {events.map((f) => {
              const i = day.indexOf(f.day), v = all[i];
              return v !== null && <circle key={f.day} cx={x(i)} cy={y(v)} r={f.day === picked ? 10 : 7} className={`${down ? styles.peakInk : styles.troughInk} ${f.hit ? styles.dotHit : f.hit === null ? styles.dotWait : styles.dotMiss}`} />;
            })}
          </svg>
        )}
      </div>
      <figcaption>
        <span><i className={`${styles.peakInk} ${styles.keyHit}`} />出现了，后来大跌</span>
        <span><i className={`${styles.peakInk} ${styles.keyMiss}`} />出现了，后来没有大跌</span>
        <span className={styles.picked}>{chosen ? <><b>{month(chosen.day)}</b>：{told(chosen, s.leans)}</> : "点一个圆点，看那次的经过。"}</span>
      </figcaption>
    </figure>
  );
}
