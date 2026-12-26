"use client";

import { useEffect, useRef, useState } from "react";

import type { Signal, Snapshot } from "@/lib/sentiment/api";
import styles from "./sentiment.module.css";

const TOP = 150, ROW = 34, GAP = 30, MONTH = 20; // 信号出现后亮 20 个交易日

/** 每种信号一条时间轴，和大盘走势上下对齐，看哪些时候叠在一起。 */
export function Timeline({ data }: { data: Snapshot }) {
  const { day, all } = data.history;
  const [width, setWidth] = useState(0);
  const [cursor, setCursor] = useState<number | null>(null);
  const [spoken, setSpoken] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const wide = width > 760, label = wide ? 230 : 0, row = wide ? ROW : 48, n = day.length;
  const groups = (["down", "up"] as const).map((leans) => data.signals.filter((s) => s.kind !== "combo" && s.kind !== "trial" && s.leans === leans));
  const combo = data.signals.find((s) => s.kind === "combo");
  const known = all.filter((v): v is number => v !== null);
  const lo = Math.min(...known), hi = Math.max(...known);
  const x = (i: number) => label + (i / Math.max(1, n - 1)) * (width - label - 4);
  const y = (v: number) => 24 + (1 - (v - lo) / (hi - lo || 1)) * (TOP - 40);
  const at = (d: string) => day.indexOf(d);
  const line = all.map((v, i) => (v === null ? "" : `${x(i).toFixed(1)},${y(v).toFixed(1)}`)).filter(Boolean).join(" ");
  const firstUp = TOP + GAP + groups[0].length * row + GAP;
  const rows = [...groups[0].map((s, k) => ({ s, top: TOP + GAP + k * row })), ...groups[1].map((s, k) => ({ s, top: firstUp + k * row }))];
  const height = firstUp + groups[1].length * row + 30;
  const years = day.flatMap((d, i) => (i === 0 || d.slice(0, 4) !== day[i - 1].slice(0, 4) ? [i] : [])).filter((_, k) => wide || k % 2 === 0);
  const litOn = (i: number) => rows.filter(({ s }) => s.lit.some(([a, b]) => a <= day[i] && day[i] <= b)).map(({ s }) => `「${s.name}」`);
  // 一段里可能算过两次，结果也可能不同，按每次的起点切开
  const pieces = (s: Signal): { from: number; to: number; hit: boolean | null }[] => s.lit.flatMap(([a, b]) => {
    if (s.again) { // 只看一天的信号：计了数的那次管它自己的一个月，前后没有计入的画成浅色
      const cuts = s.firings.filter((f) => f.day >= a && f.day <= b).map((f) => ({ from: at(f.day), to: Math.min(at(f.day) + MONTH - 1, at(b)), hit: f.hit }));
      const edges = [at(a), ...cuts.flatMap((c) => [c.from, c.to]), at(b)];
      const rest = edges.flatMap((from, k) => (k % 2 === 0 && (edges[k + 1] > from || !cuts.length) ? [{ from, to: edges[k + 1], hit: null }] : []));
      return [...rest, ...cuts];
    }
    const starts = [a, ...s.firings.map((f) => f.day).filter((d) => d > a && d <= b)];
    return starts.map((from, k) => ({ from: at(from), to: k + 1 < starts.length ? at(starts[k + 1]) : at(b), hit: s.firings.filter((f) => f.day <= from).at(-1)?.hit ?? null }));
  });
  const lit = cursor === null ? [] : litOn(cursor);

  function move(e: React.KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = Math.max(0, Math.min(n - 1, cursor === null ? n - 1 : cursor + (e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 20 : 1)));
    setCursor(i);
    setSpoken(`${day[i]}，${litOn(i).join("") || "没有信号亮着"}`);
  }

  function point(e: React.PointerEvent<HTMLDivElement>) {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setCursor(Math.max(0, Math.min(n - 1, Math.round(((px - label) / (width - label - 4)) * (n - 1)))));
  }

  return (
    <div className={styles.lanes}>
      <p className={styles.now}>
        {cursor === null ? "点一下图，看当天亮着哪些信号。" : <><b>{day[cursor]}</b>　{lit.length ? `亮着 ${lit.length} 个：${lit.join("")}` : "没有信号亮着"}</>}
      </p>
      <span className={styles.srOnly} aria-live="polite">{spoken}</span>
      <div ref={box} className={styles.plot} tabIndex={0} role="group" aria-label="信号时间轴，可用左右方向键逐日查看，按住 Shift 一次走一个月"
        onKeyDown={move} onPointerLeave={(e) => e.pointerType === "mouse" && setCursor(null)} onBlur={() => { setCursor(null); setSpoken(""); }}
        onPointerDown={point} onPointerMove={point}>
        {width > 0 && (
          <svg width={width} height={height} role="img" aria-label={`2019 年以来大盘走势，和 ${rows.length} 个信号亮着的时段`}>
            {combo?.lit.map(([a, b]) => <rect key={a} x={x(at(a))} width={Math.max(2, x(at(b)) - x(at(a)))} y={18} height={firstUp - GAP - 14} className={styles.overlap} />)}
            {years.map((i) => <g key={i}><line x1={x(i)} x2={x(i)} y1={18} y2={height - 26} className={styles.year} /><text x={Math.min(x(i) + 3, width - 32)} y={height - 8} className={styles.tick}>{day[i].slice(0, 4)}</text></g>)}
            <polyline points={line} className={styles.backLine} />
            {wide && <text x={0} y={TOP / 2} className={styles.laneName}>大盘（中证全指）</text>}
            <text x={0} y={TOP + GAP - 10} className={`${styles.laneGroup} ${styles.peakInk}`}>见顶信号</text>
            <text x={0} y={firstUp - 10} className={`${styles.laneGroup} ${styles.troughInk}`}>见底信号</text>
            {rows.map(({ s, top }) => (
              <g key={s.id} className={s.leans === "down" ? styles.peakInk : styles.troughInk}>
                <text x={0} y={wide ? top + row / 2 + 5 : top + 17} className={styles.laneName}>{s.name}</text>
                <line x1={label} x2={width} y1={top + row - 11} y2={top + row - 11} className={styles.laneLine} />
                {pieces(s).map((p) => (
                  <rect key={p.from} x={x(p.from)} width={Math.max(3, x(p.to) - x(p.from))} y={top + row - 18} height={14} rx={3} className={p.hit === null ? styles.laneWait : p.hit ? styles.laneBar : styles.laneMiss} />
                ))}
              </g>
            ))}
            {cursor !== null && <line x1={x(cursor)} x2={x(cursor)} y1={18} y2={height - 26} className={styles.hair} />}
          </svg>
        )}
      </div>
      <ul className={styles.keys}>
        <li><i className={styles.keyFull} />命中</li>
        <li><i className={styles.keyEmpty} />落空</li>
        <li><i className={styles.keyWait} />待定或没有计入</li>
        <li><i className={styles.keyOverlap} />见顶信号共振</li>
      </ul>
    </div>
  );
}

const share = (v: number | null) => (v === null ? "暂无" : `${v}%`);

/** 同时亮着几个见顶信号，之后出现大回撤的比例。 */
export function Together({ data }: { data: Snapshot }) {
  const base = data.signals.find((s) => s.kind === "combo");
  const rows = data.together.map((r) => ({ name: r.more ? `${r.count} 个及以上` : `${r.count} 个`, now: r.record.pct, then: r.earlier.pct, base: false }));
  if (base) rows.push({ name: "平时", now: base.record.base_pct, then: base.earlier.base_pct, base: true });
  const one = data.together.find((r) => r.count === 1);
  const lower = base && one && [[one.record.pct, base.record.base_pct], [one.earlier.pct, base.earlier.base_pct]].every(([a, b]) => a !== null && b !== null && a <= b);
  return (
    <>
    <table className={styles.table}>
      <caption>亮着几个见顶信号时，之后三个月大盘从高点回撤 10% 以上的概率</caption>
      <thead><tr><th scope="col">亮着的见顶信号</th><th scope="col">2019 年以来</th><th scope="col">2006 到 2018 年</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.name} className={r.base ? styles.base : undefined}>
            <th scope="row">{r.name}</th>
            {[r.now, r.then].map((v, k) => <td key={k}><span className={styles.meter} aria-hidden="true"><i style={{ width: `${v ?? 0}%` }} /></span><b>{share(v)}</b></td>)}
          </tr>
        ))}
      </tbody>
    </table>
    <p className={styles.soft}>{lower && "只亮一个时，大跌的概率并不比平时高。"}这张表按天数算，信号的命中率按次数算，所以两边数字不同。</p>
    </>
  );
}
