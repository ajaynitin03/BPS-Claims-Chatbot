import { useState } from "react";
import { api, useApi } from "../api";
import { PageHead, State, Tag, when } from "../components/ui";
import { Gaps } from "./Questions";

const RANGES: [number, string][] = [[7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"]];

const delta = (now: number | null, before: number | null, goodWhenUp = true) => {
  if (now === null || before === null) return null;
  const d = Math.round((now - before) * 10) / 10;
  if (d === 0) return <span className="delta">no change</span>;
  const good = (d > 0) === goodWhenUp;
  return <span className={`delta ${good ? "good" : "bad"}`}>{d > 0 ? "▲" : "▼"} {Math.abs(d)} pts</span>;
};

function Kpi({ label, value, extra }: { label: string; value: string; extra?: React.ReactNode }) {
  return <div className="kpi"><small>{label}</small><b>{value}</b>{extra}</div>;
}
const pct = (v: number | null) => (v === null ? "—" : `${v}%`);

/** For supervisors: what people ask, where the KCs fall short, and what to fix first. Themes first; names on request. */
export default function Insights() {
  const [days, setDays] = useState(30);
  const [open, setOpen] = useState<string | null>(null);
  const [reveal, setReveal] = useState(false);
  const summary = useApi(`/insights/summary?days=${days}`);
  const themes = useApi(`/insights/themes?days=${days}`);
  const queue = useApi(`/insights/queue?days=${days}`);
  const kcs = useApi(`/insights/kcs?days=${days}`);
  const [kc, setKc] = useState<string>("");
  const chosen = kc || kcs.data?.kcs?.[0]?.kc_id || "";
  const heat = useApi(chosen ? `/insights/heatmap?kc_id=${encodeURIComponent(chosen)}&days=${days}` : null);
  const detail = useApi(open ? `/insights/questions?theme=${encodeURIComponent(open)}&days=${days}${reveal ? "&reveal=true" : ""}` : null);
  const cur = summary.data?.current, prev = summary.data?.previous;

  return (
    <>
      <PageHead title="Insights" subtitle="What employees ask, where the Knowledge Center falls short, and what to fix first. Questions are redacted; KC text and answers are never stored here.">
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map(([d, text]) => <button key={d} className={days === d ? "on" : ""} onClick={() => setDays(d)}>{text}</button>)}
        </div>
        <a className="button" href={`/api/insights/export.csv?days=${days}`}>Export CSV</a>
      </PageHead>

      <State loading={summary.loading} error={summary.error}>
        {cur && (
          <div className="kpis">
            <Kpi label="Questions asked" value={String(cur.questions)} extra={prev?.questions ? <span className="delta">{prev.questions} before</span> : null} />
            <Kpi label="Answered from a KC" value={pct(cur.answered_pct)} extra={delta(cur.answered_pct, prev.answered_pct)} />
            <Kpi label="Not covered" value={pct(cur.not_covered_pct)} extra={delta(cur.not_covered_pct, prev.not_covered_pct, false)} />
            <Kpi label="Helpful (thumbs-up)" value={pct(cur.helpful_pct)} extra={<span className="delta">{cur.rated} rated</span>} />
            <Kpi label="People asking" value={String(cur.people)} extra={<span className="delta">{cur.off_topic + cur.blocked} refused</span>} />
          </div>
        )}
      </State>

      <div className="two">
        <section className="panel flush">
          <header className="pad"><h2>Most repeated questions</h2><span className="muted small">grouped by meaning, not exact wording</span></header>
          <State loading={themes.loading} error={themes.error} empty={themes.data && !themes.data.themes.length} emptyText="No questions yet in this period.">
            {themes.data?.themes?.length > 0 && (
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Question</th><th>KC · step</th><th className="right">Asked</th><th className="right">People</th><th>Helpful</th></tr></thead>
                <tbody>{themes.data.themes.slice(0, 12).map((t: any) => (
                  <tr key={t.key} className="clickable" tabIndex={0} onClick={() => { setOpen(open === t.key ? null : t.key); setReveal(false); }}
                    onKeyDown={(e) => e.key === "Enter" && setOpen(open === t.key ? null : t.key)}>
                    <td><b>{t.label}</b></td>
                    <td className="small">{t.kind === "gap" ? <Tag tone="bad">No KC covers this</Tag> : `${t.kc_id}${t.step ? ` · ${t.step}` : ""}`}</td>
                    <td className="right mono">{t.asked}</td><td className="right mono">{t.people}</td>
                    <td>{t.helpful_pct === null ? <span className="muted small">—</span> : <Tag tone={t.helpful_pct >= 80 ? "ok" : t.helpful_pct >= 60 ? "warn" : "bad"}>{t.helpful_pct}%</Tag>}</td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </State>
          {open && (
            <div className="drill-in">
              <div className="row between">
                <h3>Who asked this</h3>
                {reveal ? <span className="muted small">Names shown. This view was recorded in the audit log.</span>
                  : <button className="tiny" onClick={() => setReveal(true)}>Show names (audited)</button>}
              </div>
              <State loading={detail.loading} error={detail.error} empty={detail.data && !detail.data.items.length} emptyText="No questions found.">
                <ul className="asked">{detail.data?.items?.slice(0, 25).map((q: any, i: number) => (
                  <li key={i}><span>{q.question}</span><small>{reveal ? `${q.user} · ` : ""}{when(q.when)}{q.feedback === "down" ? " · 👎" : q.feedback === "up" ? " · 👍" : ""}</small></li>
                ))}</ul>
              </State>
            </div>
          )}
        </section>

        <section className="panel">
          <header><h2>KC improvement queue</h2><span className="muted small">suggestions: a KC owner reviews every change</span></header>
          <State loading={queue.loading} error={queue.error} empty={queue.data && !queue.data.items.length} emptyText="Nothing to fix yet. Suggestions appear once a question is asked three or more times.">
            <ul className="queue">{queue.data?.items?.slice(0, 8).map((i: any) => (
              <li key={i.theme + i.type}>
                <Tag tone={i.priority === "high" ? "bad" : i.priority === "medium" ? "warn" : "neutral"}>{i.priority}</Tag>
                <div><b>{i.title}</b><p className="small muted">{i.asked} asks · {i.people} {i.people === 1 ? "person" : "people"}</p>
                  <details><summary className="small">Suggested draft</summary><pre>{i.draft}</pre></details></div>
              </li>
            ))}</ul>
          </State>
        </section>
      </div>

      <section className="panel">
        <header><h2>Where people get stuck</h2>
          <select value={chosen} onChange={(e) => setKc(e.target.value)} aria-label="Knowledge Center article">
            {(kcs.data?.kcs ?? []).map((k: any) => <option key={k.kc_id} value={k.kc_id}>{k.kc_id} · {k.title}</option>)}
          </select>
        </header>
        <State loading={heat.loading} error={heat.error} empty={!chosen || (heat.data && !heat.data.steps.length)} emptyText="No step-level questions yet.">
          {heat.data && (
            <>
              <div className="heat" role="img" aria-label="Questions per step">{heat.data.steps.map((s: any) => (
                <div key={s.step} className="cell" title={`Step ${s.step}: ${s.asked} questions`}
                  style={{ background: `color-mix(in srgb, var(--navy) ${heat.data.max ? Math.round(10 + 90 * s.asked / heat.data.max) : 10}%, #fff)`, color: s.asked / (heat.data.max || 1) > 0.5 ? "#fff" : "var(--navy)" }}>
                  <b>{s.step}</b><span>{s.asked}</span>
                </div>
              ))}</div>
              <p className="small muted">Darker = more questions about that step. Click-through to the questions is in the table above.</p>
            </>
          )}
        </State>
      </section>

      <Gaps />
    </>
  );
}
