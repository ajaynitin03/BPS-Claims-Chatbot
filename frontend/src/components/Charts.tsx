import { useState } from "react";
import { label, pretty, tone } from "./ui";

type Tip = { x: number; y: number; text: string } | null;
const useTip = () => {
  const [tip, setTip] = useState<Tip>(null);
  const bind = (text: string) => ({
    onMouseMove: (e: React.MouseEvent) => setTip({ x: e.clientX + 14, y: e.clientY + 14, text }),
    onMouseLeave: () => setTip(null),
  });
  const node = tip && <div className="chart-tip" style={{ left: Math.min(tip.x, window.innerWidth - 270), top: tip.y }}>{tip.text}</div>;
  return { bind, node };
};

const RESULT_ORDER = ["SIMULATED_FAST_TRACK_PASS", "READY_FOR_UNDERWRITER", "HUMAN_REVIEW", "AWAITING_EVIDENCE", "HUMAN_DECLINE_REVIEW", "NOT_EVALUATED"];
const PRODUCTS = ["auto", "homeowners", "renters", "landlord", "life"];

/** Ribbon flow: where each product line's applications end up (latest run). */
export function FlowChart({ flow }: { flow: { product: string; result: string; count: number }[] }) {
  const { bind, node } = useTip();
  const [hot, setHot] = useState<string | null>(null);
  const W = 860, H = 300, GAPY = 10, BAR = 12, LEFT = 112, RIGHT = W - 210;
  const total = flow.reduce((a, f) => a + f.count, 0) || 1;
  const results = RESULT_ORDER.filter((r) => flow.some((f) => f.result === r));
  const unit = (H - GAPY * (Math.max(results.length, PRODUCTS.length) - 1)) / total;
  const stackNodes = (keys: string[], of: (f: any) => string) => {
    let y = 0;
    return Object.fromEntries(keys.map((k) => {
      const n = flow.filter((f) => of(f) === k).reduce((a, f) => a + f.count, 0);
      const item = { y, h: n * unit, n, used: 0 };
      y += n * unit + GAPY;
      return [k, item];
    }));
  };
  const left = stackNodes(PRODUCTS, (f) => f.product);
  const right = stackNodes(results, (f) => f.result);
  const links = PRODUCTS.flatMap((p) => results.map((r) => {
    const f = flow.find((x) => x.product === p && x.result === r);
    if (!f) return null;
    const h = f.count * unit, y0 = left[p].y + left[p].used, y1 = right[r].y + right[r].used;
    left[p].used += h; right[r].used += h;
    const x0 = LEFT + BAR, x1 = RIGHT, mx = (x0 + x1) / 2;
    return { p, r, count: f.count, d: `M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1} L${x1},${y1 + h} C${mx},${y1 + h} ${mx},${y0 + h} ${x0},${y0 + h} Z` };
  })).filter(Boolean) as { p: string; r: string; count: number; d: string }[];

  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H + 4}`} width="100%" role="img" aria-label="Flow of applications from product line to latest simulated result">
        {links.map((l, i) => (
          <path key={l.p + l.r} d={l.d} className={`ribbon ${tone(l.r)} ${hot ? (hot === l.p || hot === l.r ? "hot" : "cold") : ""}`} style={{ fill: "var(--c)", ["--i" as any]: i }}
            {...bind(`${pretty(l.p)} → ${l.r === "NOT_EVALUATED" ? "Not yet evaluated" : pretty(l.r)}: ${l.count}`)} />
        ))}
        {PRODUCTS.map((p) => (
          <g key={p} onMouseEnter={() => setHot(p)} onMouseLeave={() => setHot(null)}>
            <rect x={LEFT} y={left[p].y} width={BAR} height={left[p].h} fill="var(--ink)" />
            <text x={LEFT - 8} y={left[p].y + left[p].h / 2} textAnchor="end" dominantBaseline="central">{pretty(p)} {left[p].n}</text>
          </g>
        ))}
        {results.map((r) => (
          <g key={r} className={tone(r)} onMouseEnter={() => setHot(r)} onMouseLeave={() => setHot(null)}>
            <rect x={RIGHT} y={right[r].y} width={BAR} height={right[r].h} style={{ fill: "var(--c)" }} />
            <text x={RIGHT + BAR + 8} y={right[r].y + right[r].h / 2} dominantBaseline="central">{r === "NOT_EVALUATED" ? "Not yet evaluated" : pretty(r)} · {right[r].n}</text>
          </g>
        ))}
      </svg>
      {node}
      <details className="small"><summary className="muted">Show as table</summary>
        <table><thead><tr><th>Product</th><th>Result</th><th>Files</th></tr></thead>
          <tbody>{flow.map((f) => <tr key={f.product + f.result}><td>{pretty(f.product)}</td><td>{pretty(f.result)}</td><td>{f.count}</td></tr>)}</tbody></table>
      </details>
    </>
  );
}

const LOAD_SERIES: [string, string, string][] = [
  ["PASS", "pass", "Pass"], ["REFER", "review", "Refer"], ["PENDING_EVIDENCE", "evidence", "Pending evidence"], ["FAIL", "decline", "Adverse (fail)"],
];

/** Where files are held: outcomes per scenario in the latest runs. */
export function StationLoad({ stations, names }: { stations: Record<string, Record<string, number>>; names: Record<string, string> }) {
  const { bind, node } = useTip();
  const ids = Array.from({ length: 16 }, (_, i) => `S${String(i + 1).padStart(2, "0")}`);
  // S01 "FAIL" is the non-adverse express gate, so it is not drawn as adverse
  const value = (s: string, k: string) => (s === "S01" && k === "FAIL" ? 0 : stations[s]?.[k] ?? 0);
  const max = Math.max(1, ...ids.map((s) => LOAD_SERIES.reduce((a, [k]) => a + value(s, k), 0)));
  return (
    <>
      <div className="load" role="img" aria-label="Outcomes per scenario in latest runs">
        {ids.map((s, i) => (
          <div className="col" key={s}>
            {[...LOAD_SERIES].reverse().map(([k, cls, title]) => value(s, k) > 0 && (
              <div key={k} className={`seg ${cls}`} style={{ height: `${(value(s, k) / max) * 100}%`, ["--i" as any]: i }} {...bind(`${s} ${names[s] ?? ""}: ${value(s, k)} ${title.toLowerCase()}`)} />
            ))}
          </div>
        ))}
      </div>
      <div className="load-axis">{ids.map((s) => <span key={s}>{s.slice(1)}</span>)}</div>
      <div className="legend">{LOAD_SERIES.map(([k, cls, title]) => <span key={k} className={cls}>{title}</span>)}</div>
      {node}
      <details className="small"><summary className="muted">Show as table</summary>
        <table><thead><tr><th>Scenario</th>{LOAD_SERIES.map(([k, , t]) => <th key={k}>{t}</th>)}</tr></thead>
          <tbody>{ids.map((s) => <tr key={s}><td>{s} {names[s]}</td>{LOAD_SERIES.map(([k]) => <td key={k}>{value(s, k)}</td>)}</tr>)}</tbody></table>
      </details>
    </>
  );
}

export function Meters({ items }: { items: { name: string; value: number; cls: string }[] }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <>
      {items.map((i) => (
        <div className={`meter ${i.cls}`} key={i.name}>
          <span>{label(i.name)}</span><div><i style={{ width: `${(i.value / max) * 100}%` }} /></div><b>{i.value}</b>
        </div>
      ))}
    </>
  );
}
