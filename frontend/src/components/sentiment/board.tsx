"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type { History, Signal } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

const HORIZON = 60; // 触发后观察的交易日数，与后端一致
const RANGES = [{ label: "一年", days: 250 }, { label: "三年", days: 750 }, { label: "2019 年至今", days: Infinity }];
const LANE = 30;

type Span = { from: number; to: number; hit: boolean | null };

/** 每次触发后 60 个交易日的区间，坐标为当前视图内的下标。 */
function spansOf(signal: Signal, index: Map<string, number>, start: number, n: number): Span[] {
  return signal.firings.flatMap((f) => {
    const at = index.get(f.day);
    const end = f.end ? index.get(f.end) : at === undefined ? undefined : at + HORIZON;
    if (end === undefined) return []; // 触发早于图上第一天时，仍画出落在图内的部分
    const from = (at ?? 0) - start, to = Math.min(n - 1, end - start);
    return to <= 0 ? [] : [{ from: Math.max(0, from), to, hit: f.hit }];
  });
}

function stateText(active: boolean | null) {
  return active === null ? "待更新" : active ? "亮着" : "未亮";
}

export function Board({ history, signals }: { history: History; signals: Signal[] }) {
  const [range, setRange] = useState(() => (window.innerWidth < 760 ? 1 : 2));
  const [picked, setPicked] = useState(signals[0]?.id);
  const [cursor, setCursor] = useState<number | null>(null);
  const [spoken, setSpoken] = useState(""); // 只在键盘移动时播报
  const [width, setWidth] = useState(0);
  const [height, setHeight] = useState(0);
  const plot = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = plot.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      setWidth(entry.contentRect.width);
      setHeight(entry.contentRect.height);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const start = Math.max(0, history.day.length - RANGES[range].days);
  const day = useMemo(() => history.day.slice(start), [history, start]);
  const sh = useMemo(() => history.sh.slice(start), [history, start]);
  const index = useMemo(() => new Map(history.day.map((d, i) => [d, i])), [history]);
  const n = day.length;
  const lanes = useMemo(() => signals.map((s) => ({ signal: s, spans: spansOf(s, index, start, n) })), [signals, index, start, n]);
  const current = lanes.find((l) => l.signal.id === picked) ?? lanes[0];

  const known = sh.filter((v): v is number => v !== null);
  const lo = Math.min(...known), hi = Math.max(...known);
  const x = (i: number) => (n > 1 ? (i / (n - 1)) * width : 0);
  const y = (v: number) => 14 + (1 - (v - lo) / (hi - lo || 1)) * (height - 44);
  const line = (from: number, to: number) => {
    let d = "";
    for (let i = from; i <= to; i++) { const v = sh[i]; if (v !== null) d += `${d ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; }
    return d;
  };
  const ridge = useMemo(() => (width ? line(0, n - 1) : ""), [sh, width, height]); // eslint-disable-line react-hooks/exhaustive-deps
  const levels = [2500, 3000, 3500, 4000, 4500, 5000].filter((v) => v > lo && v < hi);
  const years = day.flatMap((d, i) => {
    const size = range === 0 ? 7 : 4;
    return i > 0 && d.slice(0, size) !== day[i - 1].slice(0, size) ? [{ i, label: range === 0 ? `${Number(d.slice(5, 7))} 月` : d.slice(0, 4) }] : [];
  }).filter((_, k) => range !== 0 || width > 620 || k % 3 === 0);

  function describe(i: number) {
    const on = lanes.filter((l) => l.spans.some((s) => i >= s.from && i <= s.to)).map((l) => l.signal.name);
    return { value: sh[i] === null ? "暂无" : (sh[i] as number).toFixed(0), on };
  }
  function move(clientX: number) {
    const rect = plot.current?.getBoundingClientRect();
    if (!rect || clientX < rect.left - 4 || clientX > rect.right + 4) return setCursor(null);
    setCursor(Math.max(0, Math.min(n - 1, Math.round(((clientX - rect.left) / rect.width) * (n - 1)))));
  }
  const tone = (s: Signal) => (s.leans === "up" ? styles.up : styles.down);
  const hair = cursor !== null && <line x1={x(cursor)} x2={x(cursor)} y1={0} y2="100%" className={styles.hair} />;
  const now = cursor !== null ? describe(cursor) : null;

  return (
    <section aria-labelledby="board-title" className={styles.board}>
      <div className={styles.boardHead}>
        <h2 id="board-title" className={styles.srOnly}>信号谱</h2>
        <p className={styles.readout}>
          {now && cursor !== null ? (
            <><b>{day[cursor]}</b> 上证指数 {now.value}{now.on.length ? `，在 ${now.on.join("、")} 触发后的 60 个交易日内` : "，没有信号在观察期内"}</>
          ) : current && (
            <><b>{current.signal.name}</b> {current.signal.summary}</>
          )}
        </p>
        <div role="group" aria-label="时间范围" className={styles.ranges}>
          {RANGES.map((r, i) => (
            <button key={r.label} aria-pressed={i === range} onClick={() => { setRange(i); setCursor(null); }}>{r.label}</button>
          ))}
        </div>
      </div>
      <p className={styles.srOnly} aria-live="polite">{spoken}</p>

      <div className={styles.score} onPointerMove={(e) => move(e.clientX)} onPointerLeave={() => setCursor(null)}>
        <div className={styles.indexRow}>
          <p className={styles.laneName}>上证指数</p>
          <div
            ref={plot} className={styles.ridge} tabIndex={0} role="group" aria-label="走势图，用左右方向键逐日查看"
            onPointerDown={(e) => move(e.clientX)} onBlur={() => setCursor(null)}
            onKeyDown={(e) => {
              if (e.key === "Escape") setCursor(null);
              if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
              e.preventDefault();
              const next = Math.max(0, Math.min(n - 1, (cursor ?? n - 1) + (e.key === "ArrowLeft" ? -1 : 1)));
              const d = describe(next);
              setCursor(next);
              setSpoken(`${day[next]}，上证指数 ${d.value}，${d.on.length ? `观察期内：${d.on.join("、")}` : "没有信号在观察期内"}`);
            }}
          >
            {width > 0 && (
              <svg width={width} height={height} aria-hidden="true">
                <path d={`${ridge}L${width},${height}L0,${height}Z`} className={styles.ridgeFill} />
                {levels.map((v) => <g key={v}><line x1={0} x2={width} y1={y(v)} y2={y(v)} className={styles.level} /><text x={width < 520 ? 4 : -10} y={y(v) + (width < 520 ? -5 : 4)} textAnchor={width < 520 ? "start" : "end"} className={`${styles.tick} ${styles.levelText}`}>{v}</text></g>)}
                <path d={ridge} className={styles.ridgeLine} />
                {current?.spans.map((s) => (
                  <path key={s.from} d={line(s.from, s.to)} className={`${styles.wake} ${tone(current.signal)} ${s.hit === null ? styles.wakePending : s.hit ? "" : styles.miss}`} />
                ))}
                {years.map((t) => <text key={t.i} x={x(t.i)} y={height - 8} textAnchor={x(t.i) > width - 40 ? "end" : "start"} className={styles.tick}>{t.label}</text>)}
                {hair}
              </svg>
            )}
          </div>
          <p className={styles.laneScore}><strong>{known.at(-1)?.toFixed(0)}</strong></p>
        </div>

        {lanes.map(({ signal: s, spans }) => (
          <button key={s.id} className={styles.lane} aria-pressed={s.id === current?.signal.id} onClick={() => setPicked(s.id)}>
            <span className={styles.laneName}>
              {s.name}
              <small className={tone(s)}>{s.leans === "up" ? "▲ 偏涨" : "▼ 偏跌"}</small>
            </span>
            <span className={`${styles.lanePlot} ${tone(s)}`}>
              <svg width={width} height={LANE} aria-hidden="true">
                <line x1={0} x2={width} y1={LANE / 2} y2={LANE / 2} className={styles.level} />
                {spans.map((p) => (
                  <rect
                    key={p.from} x={x(p.from) + 1} width={Math.max(3, x(p.to) - x(p.from) - 2)} y={8} height={LANE - 16} rx={2}
                    className={p.hit === null ? styles.pending : p.hit ? styles.hit : styles.missed}
                  />
                ))}
                {hair}
              </svg>
            </span>
            <span className={styles.laneScore}>
              <strong>{s.score ?? "暂无"}</strong>
              <small className={s.active ? styles.lit : undefined}>{stateText(s.active)}</small>
            </span>
          </button>
        ))}
      </div>
      <ul className={styles.key}>
        <li><i className={styles.keyHit} />说中了</li>
        <li><i className={styles.keyMiss} />没说中</li>
        <li><i className={styles.keyPending} />还没满 60 个交易日</li>
        <li>右侧是强度分，50 分等于随便挑一天</li>
      </ul>
    </section>
  );
}
