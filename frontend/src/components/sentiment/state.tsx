"use client";

import type { Snapshot } from "@/lib/sentiment/api";
import { Flow } from "./flow";
import styles from "./sentiment.module.css";

type Level = { name: string; from: number };
const level = (levels: Level[], score: number) => levels.filter((l) => score >= l.from).at(-1) ?? levels[0];
const YEAR = 250;
const signed = (v: number, up: string, down: string) => (v === 0 ? "持平" : `${v > 0 ? up : down} ${Math.abs(v)}%`);

/** 两个读数合成一句话。温度看热不热，韧性看稳不稳，都是 0 到 100。 */
export function verdict(data: Snapshot) {
  const { temperature: t, fragility: f } = data;
  if (t.score === null || f.strength === null) return null;
  const strength = f.strength, heat = level(t.bands, t.score).name, firm = level(t.strengths, strength).name, year = yearChange(data.history.all);
  return {
    heat, firm, strength, temperature: t.score, title: `${heat}、${firm}`, headline: `市场${heat === "适中" ? "温度适中" : heat}，走势${firm}`,
    meaning: [
      year === null ? "" : `大盘比一年前${signed(year, "高", "低")}。`,
      firm === t.strengths[0].name ? "市场脆弱时容易大起大落，之后三个月里，大跌和大反弹都比平时多。" : strength < 50 ? "走势偏弱，还没到脆弱的程度。" : "走势比较稳。",
    ].join(""),
  };
}

/** 大盘和一年前比，单位 %。 */
function yearChange(all: (number | null)[]): number | null {
  const known = all.filter((v): v is number => v !== null), now = known.at(-1), then = known.at(-1 - YEAR);
  return now && then ? Math.round(100 * (now / then - 1)) : null;
}

function Bar({ value, heat = false }: { value: number; heat?: boolean }) {
  return <span className={`${styles.bar} ${heat ? styles.heat : ""}`} aria-hidden="true"><i style={{ left: `${value}%` }} /></span>;
}

const GAUGES: Record<string, { name: string; fact: (v: number) => string }> = {
  turnover: { name: "成交额", fact: (v) => `近一个月日均 ${(v / 1e4).toFixed(2)} 万亿元` },
  small_share: { name: "小盘股热度", fact: (v) => `每成交 100 元，约 ${v.toFixed(0)} 元是小盘股（中证 1000）` },
  margin_share: { name: "两融交易热度", fact: (v) => `每成交 100 元，约 ${v.toFixed(0)} 元是融资融券交易` },
  guarantee: { name: "两融账户宽裕度", fact: (v) => `平均每欠 100 元，账户里有 ${v.toFixed(0)} 元资产（维持担保比例）` },
  erp: { name: "股票相对国债的估值", fact: (v) => `股票的盈利收益率（市盈率的倒数）比十年期国债收益率${v >= 0 ? "高" : "低"} ${Math.abs(v).toFixed(2)} 个百分点。${v >= 0 ? "高得越多，股票越便宜，这一项的数字越低" : "说明股票偏贵"}` },
};
/** 分位数越高越脆弱，展示时反过来，越靠右越稳。 */
const PARTS: Record<string, { name: string; ends: [string, string] }> = {
  downside: { name: "近三个月的跌势", ends: ["猛", "缓"] },
  trend: { name: "大盘相对半年线", ends: ["低", "高"] },
  breadth: { name: "站上半年线的板块", ends: ["少", "多"] },
  illiquidity: { name: "小盘股流动性", ends: ["差", "好"] },
};

function Dials({ state }: { state: NonNullable<ReturnType<typeof verdict>> }) {
  return (
    <div className={styles.dials}>
      <div className={styles.dial}>
        <p><span className={styles.soft}>温度</span><strong>{state.temperature}</strong><b>{state.heat}</b></p>
        <Bar value={state.temperature} heat />
        <p className={styles.ends} aria-hidden="true"><span>冷</span><span>热</span></p>
      </div>
      <div className={styles.dial}>
        <p><span className={styles.soft}>韧性</span><strong>{state.strength}</strong><b>{state.firm}</b></p>
        <Bar value={state.strength} />
        <p className={styles.ends} aria-hidden="true"><span>弱</span><span>强</span></p>
      </div>
    </div>
  );
}

/** 首屏只放两个读数和一句话；full 是完整的版块。 */
export function State({ data, full = false }: { data: Snapshot; full?: boolean }) {
  const state = verdict(data), { temperature: t, fragility: f, history: h } = data;
  const share = data.readings.find((r) => r.id === "small_share")?.percentile;
  const now = yearChange(h.all), band = t.score === null ? null : level(t.bands, t.score) as Snapshot["temperature"]["bands"][number];
  if (!full) return state && (
    <>
      <Dials state={state} />
      <div className={styles.intro}><p><b>{state.meaning}</b> <a href="#state">怎么算的</a></p></div>
    </>
  );
  return (
    <section id="state" aria-labelledby="state-title" className={styles.band}>
      <div className={styles.lead}>
        <h2 id="state-title">市场状态{state && `：${state.title}`}</h2>
        <p>温度看市场热不热，由五个指标合成；韧性看走势稳不稳，由四个指标合成。两个数都从 0 到 100，是和近三年比出来的。</p>
      </div>
      <div className={styles.pair}>
        <div className={styles.panel}>
          <h3>温度{state && ` ${state.temperature}，${state.heat}`}</h3>
          {band?.year_pct != null && now !== null && <p>过去{band.name === "适中" && "温度"}{band.name}的时候，大盘通常比一年前{signed(band.year_pct, "高", "低")}。这次{signed(now, "高", "低")}{now < 0 && now < band.year_pct ? "，跌得比通常更深" : now > 0 && now > band.year_pct ? "，涨得比通常更多" : ""}。</p>}
          <dl className={styles.parts}>
            {data.readings.map((r) => {
              const g = GAUGES[r.id];
              return g && (
                <div key={r.id} className={styles.part}>
                  <dt>{g.name}</dt>
                  <dd className={styles.scale}>{r.percentile === null ? "暂无数据" : <><Bar value={r.percentile} heat /><b>{r.percentile}</b></>}</dd>
                  {r.value !== null && <dd className={styles.soft}>{g.fact(r.value)}</dd>}
                </div>
              );
            })}
          </dl>
          <p className={styles.soft}>每个数字是它在近三年里的位置{share && `，比如小盘股热度 ${share}，就是只比 ${share}% 的日子高`}。五项平均就是温度。</p>
        </div>
        <div className={styles.panel}>
          <h3>韧性{state && ` ${state.strength}，${state.firm}`}</h3>
          <p>
            {state && state.firm !== t.strengths[0].name && `低于 ${t.strengths[1].from} 算脆弱。`}市场脆弱时容易大起大落：之后三个月内，大盘从高点回撤 10% 以上的概率是 {f.record.fall}%（平时 {f.record.fall_base}%），从低点反弹 10% 以上的概率是 {f.record.rise}%（平时 {f.record.rise_base}%）。
          </p>
          <dl className={styles.parts}>
            {f.parts.map((p) => {
              const q = PARTS[p.id];
              return q && (
                <div key={p.id} className={styles.part}>
                  <dt>{q.name}</dt>
                  <dd className={styles.scale}>{p.percentile === null ? "暂无数据" : <><Bar value={100 - p.percentile} /><b>{100 - p.percentile}</b></>}</dd>
                  <dd className={`${styles.soft} ${styles.ends}`} aria-hidden="true"><span>{q.ends[0]}</span><span>{q.ends[1]}</span></dd>
                </div>
              );
            })}
          </dl>
          <p className={styles.soft}>同样是和近三年比，四项平均就是韧性。</p>
        </div>
      </div>
      <div className={styles.panel}>
        <div className={styles.pair}>
          <div>
            <h3>温度走势</h3>
            <Flow day={h.day} market={h.all} values={h.temperature} name="温度" format={(v) => `${v}，${level(t.bands, v).name}`} bands={{ cold: 20, hot: 80 }} />
          </div>
          <table className={styles.table}>
            <caption>各档温度下，大盘和一年前比（2013 年以来）</caption>
            <thead><tr><th scope="col">温度</th><th scope="col">通常涨跌</th><th scope="col">比一年前高的天数占比</th></tr></thead>
            <tbody>
              {[...t.bands].reverse().map((b, k, list) => (
                <tr key={b.name} className={b.name === band?.name ? styles.here : undefined}>
                  <th scope="row">{b.name} <span>{b.from}–{k ? list[k - 1].from - 1 : 100}</span></th>
                  <td>{b.year_pct === null ? "暂无" : signed(b.year_pct, "涨", "跌")}</td>
                  <td>{b.up_pct === null ? "暂无" : `${b.up_pct}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>温度主要反映大盘过去一年是涨是跌，看不出接下来的方向。冷清不等于见底：2018 年 5 月和 2023 年 8 月降到冷清以后，大盘又跌了两成多。火热也不等于见顶：2025 年 8 月升到火热以后，大盘又涨了两成多，2026 年 5 月才见顶。</p>
      </div>
    </section>
  );
}

const last = (values: (number | null)[]) => values.reduce<number>((found, v, i) => (v === null ? found : i), 0);
/** 和 days 个交易日前比，变化多少 %。 */
function since(values: (number | null)[], days: number): number | null {
  const i = last(values), now = values[i], then = values[i - days];
  return now && then ? 100 * (now / then - 1) : null;
}
const flow = (change: number | null, edge: number) => (change === null ? 0 : change <= -edge ? -1 : change >= edge ? 1 : 0);
const word = (way: number) => (way < 0 ? "减少" : way > 0 ? "增加" : "变化不大");
const BUYS = ["2023-10-23", "2024-02-06", "2025-04-07"]; // 中央汇金公告买入 ETF 的日子

export function Money({ data }: { data: Snapshot }) {
  const { history: h, money: m } = data;
  const margin = since(h.margin, 60), month = since(h.margin, 20);
  const debt = flow(margin, 5), fund = flow(since(h.etf, 60), 10);
  const j = last(h.etf), i = last(h.margin), shares = h.etf[j], before = h.etf[j - 60], balance = h.margin[i];
  const peak = Math.max(...h.margin.filter((v): v is number => v !== null)), top = h.day[h.margin.indexOf(peak)];
  const trillion = (v: number) => `${(v / 1e4).toFixed(2)} 万亿元`;
  return (
    <section aria-labelledby="money-title" className={styles.band}>
      <div className={styles.lead}>
        <h2 id="money-title">资金动向：近三个月{debt === fund ? `融资和 ETF 都${debt ? "在" : ""}${word(debt)}` : `融资${word(debt)}，ETF ${word(fund)}`}</h2>
        <p>这里看两个数：融资余额是股民借来买股票的钱，ETF 份额是国家队常买的三只 ETF 有多少份。{debt < 0 && fund > 0 && "和三个月前比，借来的钱少了，ETF 份额多了，大盘下跌时常常是这样。过去出现这种局面，之后三个月有涨有跌，不能说明已经见底。"}</p>
      </div>
      <div className={styles.pair}>
        <div className={styles.panel}>
          <h3>融资余额</h3>
          <p className={styles.big}>{balance ? trillion(balance) : "暂无"}</p>
          {margin !== null && month !== null && <p>三个月{signed(+margin.toFixed(1), "增加", "减少")}，近一个月{signed(+month.toFixed(1), "增加", "减少")}。最高是 {Number(top.slice(0, 4))} 年 {Number(top.slice(5, 7))} 月的 {trillion(peak)}。</p>}
          <Flow day={h.day} market={h.all} values={h.margin} name="融资余额" format={trillion} />
          <p>股民向券商借来买股票、还没还的钱，能看出大家敢不敢借钱炒股。它基本跟着大盘走：2019 年以来，大盘一个月涨 5% 以上时，余额同期有 {m.margin_rise}% 的时候也在增加；跌 5% 以上时，有 {m.margin_fall}% 的时候也在减少。它往往比大盘慢几天，不能用来判断后市。</p>
        </div>
        <div className={styles.panel}>
          <h3>三只宽基 ETF 的份额</h3>
          <p className={styles.big}>{shares ? `${shares.toFixed(0)} 亿份` : "暂无"}</p>
          {before && <p>三个月前是 {before.toFixed(0)} 亿份。</p>}
          <Flow day={h.day} market={h.all} values={h.etf} name="ETF 份额" format={(v) => `${v.toFixed(0)} 亿份`} notes={BUYS} />
          <p>沪深300ETF、上证50ETF 和中证500ETF 加起来有多少份，申购就增加，赎回就减少。国家队（中央汇金）托底时常买这几只，竖线是它三次公告买入的日子。</p>
          <p>2025 年底，沪深300ETF 和上证50ETF 八成以上的份额在汇金手里，2026 年上半年减掉了一大半。10 月中旬以来份额又快速回升，媒体多认为有国家队在买，目前还没有公开的持有人名单可以证实。</p>
          <p>2018 年以来，大盘一个月跌 5% 以上时，份额同期有 {m.etf_fall}% 的时候在增加，平时是 {m.etf_any}%，可见大跌时份额更容易增加。份额大增不等于见底：2023 年 8 月起半年里份额翻了一倍，大盘又跌了 26%。</p>
        </div>
      </div>
    </section>
  );
}
