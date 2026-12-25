"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import type { Firing, Signal, Snapshot } from "@/lib/sentiment/api";
import { date, month, told, Trend } from "./trend";
import styles from "./sentiment.module.css";

const SINCE = "2019-01-01", BIG = 10;
export const recent = (s: Signal) => s.firings.filter((f) => f.day >= SINCE);
const verdict = (f: Firing) => (f.hit === null ? "待定" : f.hit ? "命中" : "落空");

const NARROW = "(max-width: 1040px)"; // 和样式里的是同一条，宽度带小数时也不会各算各的
const watch = (change: () => void) => { const m = window.matchMedia(NARROW); m.addEventListener("change", change); return () => m.removeEventListener("change", change); };
const useWide = () => useSyncExternalStore(watch, () => !window.matchMedia(NARROW).matches, () => true);

/** 选中那次的大盘走势，加粗的是信号出现后的三个月。 */
function View({ data, signal: s, firing: f }: { data: Snapshot; signal: Signal; firing: Firing }) {
  const { day, all } = data.history;
  if (!day.includes(f.day)) return null;
  return (
    <div className={styles.view}>
      <p><b>{date(f.day)}出现</b>，{f.hit === null ? "还不满三个月" : `大盘${told(f, s.leans)}`}。</p>
      <Trend key={f.day} day={day} all={all} firing={f} leans={s.leans} label={`「${s.name}」${month(f.day)}前后的大盘走势`} height={280} />
      <Link className={styles.link} prefetch={false} href={`/sentiment/record/${s.id}-${f.day}`}>看这次的大图</Link>
    </div>
  );
}

/** 每次一行：先走反多少，后来走对多少，过了 10% 那条线才算命中。点一行看那次的走势。 */
export function Past({ data, signal }: { data: Snapshot; signal: Signal }) {
  const [picked, setPicked] = useState(() => latest(signal));
  return <List data={data} signal={signal} picked={picked} onPick={setPicked} />;
}

/** 上面一条大盘线，下面每次一行。点圆点和点行是一回事。 */
export function WhereAndPast({ data, signal }: { data: Snapshot; signal: Signal }) {
  const [picked, setPicked] = useState(() => latest(signal));
  const box = useRef<HTMLDivElement>(null);
  function pick(day: string) {
    setPicked(day);
    // 窄屏上列表离图远，带读者过去看
    if (window.matchMedia(NARROW).matches) requestAnimationFrame(() => box.current?.querySelector("[aria-expanded=true]")?.closest("li")?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }
  return <div ref={box}><Where data={data} signal={signal} picked={picked} onPick={pick} /><List data={data} signal={signal} picked={picked} onPick={setPicked} /></div>;
}

/** 最近一次有结果的；都还没有结果就取最近一次。 */
const latest = (s: Signal) => ([...recent(s)].reverse().find((f) => f.hit !== null) ?? recent(s).at(-1))?.day ?? null;

function List({ data, signal: s, picked, onPick }: { data: Snapshot; signal: Signal; picked: string | null; onPick: (day: string | null) => void }) {
  const wide = useWide();
  const down = s.leans === "down", events = [...recent(s)].reverse();
  const top = Math.max(15, ...events.flatMap((f) => [f.early ?? 0, f.swing ?? 0]));
  const width = (v: number | null) => ({ width: `${((v ?? 0) / top) * 100}%` });
  const chosen = events.find((f) => f.day === picked) ?? (wide ? events.find((f) => f.day === latest(s)) : undefined);
  return (
    <div className={styles.pastBox}>
    <div className={styles.pastList}>
      <p className={styles.pastHead} aria-hidden="true">
        <span>时间</span><span>先{down ? "涨" : "跌"}多少</span><span>再从{down ? "高点回撤" : "低点反弹"}多少（虚线是 10%）</span><span>结果</span>
      </p>
      <ol>
        {events.map((f) => (
          <li key={f.day} className={f === chosen ? styles.chosen : undefined}>
            <button {...(wide ? { "aria-pressed": f === chosen } : { "aria-expanded": f === chosen })} aria-label={`${month(f.day)}那次的走势`} onClick={() => onPick(!wide && f === chosen ? null : f.day)}>{month(f.day)}</button>
            {f.hit === null ? <span className={styles.pastWait}>还不满三个月</span> : (
              <>
                <span className={styles.pastBar}><i className={down ? styles.upBar : styles.downBar} style={width(f.early)} /><b><span className={styles.srOnly}>先{down ? "涨" : "跌"}</span>{f.early}%</b></span>
                <span className={`${styles.pastBar} ${styles.goal}`} style={{ "--goal": BIG / top, "--end": Math.max(f.swing ?? 0, BIG) / top } as React.CSSProperties}>
                  <i className={down ? styles.downBar : styles.upBar} style={width(f.swing)} /><b><span className={styles.srOnly}>再{down ? "回撤" : "反弹"}</span>{f.swing}%</b>
                </span>
              </>
            )}
            <span className={`${styles.result} ${!f.hit ? styles.wait : down ? styles.peakInk : styles.troughInk}`}>{verdict(f)}</span>
            {!wide && f === chosen && <View data={data} signal={s} firing={f} />}
          </li>
        ))}
      </ol>
    </div>
    {wide && chosen && <View data={data} signal={s} firing={chosen} />}
    </div>
  );
}

const H = 270;

/** 一条大盘线，加上每次出现的那一天。实心是命中，空心是落空。 */
function Where({ data, signal: s, picked, onPick }: { data: Snapshot; signal: Signal; picked: string | null; onPick: (day: string) => void }) {
  const down = s.leans === "down", { day, all } = data.history, events = recent(s).filter((f) => day.includes(f.day));
  const [width, setWidth] = useState(0);
  const [near, setNear] = useState<string | null>(null); // 鼠标靠近的那次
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
  const chosen = events.find((f) => f.day === (near ?? picked));
  function closest(e: React.MouseEvent<HTMLDivElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    const gap = (f: Firing) => { const i = day.indexOf(f.day); return Math.hypot(x(i) - (e.clientX - r.left), y(all[i] ?? lo) - (e.clientY - r.top)); };
    const f = events.reduce<Firing | null>((a, b) => (a && gap(a) <= gap(b) ? a : b), null);
    return f && gap(f) < 30 ? f.day : null;
  }
  return (
    <figure className={styles.where}>
      <div ref={box} className={styles.plot} style={{ minHeight: H }} onClick={(e) => { const hit = closest(e); if (hit) onPick(hit); }}
        onPointerMove={(e) => e.pointerType === "mouse" && setNear(closest(e))} onPointerLeave={() => setNear(null)}>
        {width > 0 && (
          <svg width={width} height={H} role="img" aria-label={`2019 年以来的大盘走势，标出「${s.name}」出现的 ${events.length} 天，每次的结果见下面的列表`}>
            <line x1={0} x2={width} y1={H - 28} y2={H - 28} className={styles.axis} />
            {years.map((i) => <text key={i} x={Math.min(x(i), width - 32)} y={H - 9} className={styles.tick}>{day[i].slice(0, 4)}</text>)}
            <polyline points={line} className={styles.backLine} />
            {events.map((f) => {
              const i = day.indexOf(f.day), v = all[i];
              return v !== null && <circle key={f.day} cx={x(i)} cy={y(v)} r={f === chosen ? 10 : 7} className={`${down ? styles.peakInk : styles.troughInk} ${f.hit ? styles.dotHit : f.hit === null ? styles.dotWait : styles.dotMiss}`} />;
            })}
          </svg>
        )}
      </div>
      <figcaption>
        <span><i className={`${styles.peakInk} ${styles.keyHit}`} />命中，三个月内大跌</span>
        <span><i className={styles.peakInk} />落空</span>
        <span className={styles.picked}>{chosen ? <><b>{month(chosen.day)}</b>：{told(chosen, s.leans)}</> : "点圆点看那次的走势。"}</span>
      </figcaption>
    </figure>
  );
}
