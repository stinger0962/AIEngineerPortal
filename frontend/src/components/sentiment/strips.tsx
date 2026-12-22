"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type { History } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

type Key = "sh" | "margin" | "etf" | "fragility";
const STRIPS: { key: Key; name: string; note: string; color: string; height: number; format: (v: number) => string }[] = [
  { key: "sh", name: "上证指数", note: "收盘", color: "#1b2a34", height: 150, format: (v) => v.toFixed(0) },
  { key: "margin", name: "融资余额", note: "借钱买股票的人", color: "#b3372f", height: 110, format: (v) => `${(v / 1e4).toFixed(2)} 万亿` },
  { key: "etf", name: "宽基 ETF 份额", note: "300、50、500 三只，大资金常用的通道", color: "#1f6fb2", height: 110, format: (v) => `${v.toFixed(0)} 亿份` },
  { key: "fragility", name: "市场脆弱度", note: "75 以上为高位", color: "#7a5a00", height: 90, format: (v) => v.toFixed(0) },
];
const RANGES = [{ label: "一年", days: 250 }, { label: "三年", days: 750 }, { label: "2019 年至今", days: Infinity }];
const PAD_TOP = 30;
const PAD_BOTTOM = 10;

function bounds(values: (number | null)[], key: Key): [number, number] {
  if (key === "fragility") return [0, 100];
  const known = values.filter((v): v is number => v !== null);
  if (!known.length) return [0, 1];
  const lo = Math.min(...known), hi = Math.max(...known);
  const pad = (hi - lo) * 0.06 || 1;
  return [lo - pad, hi + pad];
}

export function Strips({ history, threshold, divergence }: { history: History; threshold: number; divergence: string[] }) {
  const [range, setRange] = useState(1);
  const [width, setWidth] = useState(0);
  const [cursor, setCursor] = useState<number | null>(null);
  const [spoken, setSpoken] = useState(""); // 只在键盘移动时播报，指针移动不打扰
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const view = useMemo(() => {
    const from = Math.max(0, history.day.length - RANGES[range].days);
    return {
      day: history.day.slice(from), sh: history.sh.slice(from), margin: history.margin.slice(from),
      etf: history.etf.slice(from), fragility: history.fragility.slice(from),
    };
  }, [history, range]);

  const n = view.day.length;
  const x = (i: number) => (n > 1 ? (i / (n - 1)) * width : 0);
  const total = STRIPS.reduce((sum, s) => sum + s.height, 0);
  const at = cursor ?? n - 1;
  // 默认显示最近一个已公布的值；逐日查看时如实显示当天是否有值
  const shown = (key: Key) => {
    if (cursor !== null) return at;
    for (let i = n - 1; i >= 0; i--) if (view[key][i] !== null) return i;
    return n - 1;
  };
  const marks = view.day.flatMap((d, i) => (divergence.includes(d) ? [i] : []));
  const ticks = view.day.flatMap((d, i) => {
    if (i === 0) return [];
    const unit = range === 0 ? 7 : 4;
    return d.slice(0, unit) !== view.day[i - 1].slice(0, unit) ? [{ i, label: d.slice(0, unit) }] : [];
  }).filter((_, k, all) => range !== 0 || width > 640 || k % Math.ceil(all.length / 4) === 0);

  function move(clientX: number) {
    const rect = box.current?.getBoundingClientRect();
    if (rect) setCursor(Math.max(0, Math.min(n - 1, Math.round(((clientX - rect.left) / rect.width) * (n - 1)))));
  }

  let top = 0;
  return (
    <section aria-labelledby="strips-title">
      <div className={styles.sectionHead}>
        <h2 id="strips-title">谁在买，谁在卖</h2>
        <div role="group" aria-label="时间范围" className={styles.ranges}>
          {RANGES.map((r, i) => (
            <button key={r.label} aria-pressed={i === range} onClick={() => { setRange(i); setCursor(null); }}>{r.label}</button>
          ))}
        </div>
      </div>
      <p className={styles.readout}>{view.day[at]}</p>
      <p className={styles.srOnly} aria-live="polite">{spoken}</p>
      <div
        ref={box} className={styles.strips} tabIndex={0} role="group"
        aria-label="四条同轴走势图，用左右方向键逐日查看"
        onPointerMove={(e) => move(e.clientX)} onPointerDown={(e) => move(e.clientX)} onPointerLeave={() => setCursor(null)}
        onKeyDown={(e) => {
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          const next = Math.max(0, Math.min(n - 1, at + (e.key === "ArrowLeft" ? -1 : 1)));
          setCursor(next);
          setSpoken([view.day[next], ...STRIPS.map((s) => { const v = view[s.key][next]; return `${s.name} ${v === null ? "暂无" : s.format(v)}`; })].join("，"));
        }}
      >
        {STRIPS.map((s) => {
          const y0 = top;
          top += s.height;
          const v = view[s.key][shown(s.key)];
          return (
            <div key={s.key} className={styles.stripLabel} style={{ top: y0 + 6 }}>
              <i style={{ background: s.color }} aria-hidden="true" />
              <b>{s.name}</b><span className={styles.stripNote}>{s.note}</span>
              <strong>{v === null || v === undefined ? "暂无" : s.format(v)}</strong>
            </div>
          );
        })}
        <svg width={width} height={total + 24} aria-hidden="true">
          {(() => {
            let y0 = 0;
            return STRIPS.map((s) => {
              const start = y0;
              y0 += s.height;
              const values = view[s.key];
              const [lo, hi] = bounds(values, s.key);
              const y = (v: number) => start + PAD_TOP + (1 - (v - lo) / (hi - lo)) * (s.height - PAD_TOP - PAD_BOTTOM);
              let pen = false;
              const path = values.map((v, i) => {
                if (v === null) { pen = false; return ""; }
                const cmd = `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
                pen = true;
                return cmd;
              }).join("");
              const dot = shown(s.key);
              const v = values[dot];
              return (
                <g key={s.key}>
                  {start > 0 && <line x1={0} x2={width} y1={start} y2={start} stroke="#dfe5e9" />}
                  {s.key === "fragility" && <line x1={0} x2={width} y1={y(threshold)} y2={y(threshold)} stroke="#8b98a1" strokeDasharray="3 4" />}
                  <path d={path} fill="none" stroke={s.color} strokeWidth={range === 2 ? 1.5 : 2} strokeLinejoin="round" />
                  {s.key === "sh" && marks.map((i) => {
                    const my = values[i] === null ? start + 40 : y(values[i] as number);
                    return <path key={i} d={`M${x(i)},${my - 6}l-5,-9h10z`} fill="#b3372f" stroke="#fff" />;
                  })}
                  {v !== null && v !== undefined && <circle cx={x(dot)} cy={y(v)} r={4} fill={s.color} stroke="#fff" strokeWidth={2} />}
                </g>
              );
            });
          })()}
          {cursor !== null && <line x1={x(at)} x2={x(at)} y1={0} y2={total} stroke="#5b6b76" />}
          <line x1={0} x2={width} y1={total} y2={total} stroke="#8b98a1" />
          {ticks.map((t) => (
            <text key={t.label} x={x(t.i)} y={total + 17} textAnchor={x(t.i) > width - 40 ? "end" : "start"} className={styles.tick}>{t.label}</text>
          ))}
        </svg>
      </div>
      <p className={styles.caption}>
        <svg width="11" height="10" aria-hidden="true"><path d="M5.5,10l-5,-9h10z" fill="#b3372f" /></svg> 两融与指数背离触发的日期。融资余额和 ETF 份额次日公布，图中按公布时间排列。
      </p>
      <details className={styles.details}>
        <summary>查看月末数据表</summary>
        <div className={styles.tableWrap}>
          <table>
            <thead><tr><th>日期</th>{STRIPS.map((s) => <th key={s.key}>{s.name}</th>)}</tr></thead>
            <tbody>
              {view.day.map((d, i) => ({ d, i }))
                .filter(({ d, i }) => i === n - 1 || d.slice(0, 7) !== view.day[i + 1].slice(0, 7)).reverse()
                .map(({ d, i }) => (
                  <tr key={d}><th scope="row">{d}</th>{STRIPS.map((s) => { const v = view[s.key][i]; return <td key={s.key}>{v === null ? "暂无" : s.format(v)}</td>; })}</tr>
                ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
