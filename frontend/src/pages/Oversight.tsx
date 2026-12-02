import { FormEvent, useState } from "react";
import { api, toast, useAction, useApi } from "../api";
import AcademyTeam from "../components/AcademyTeam";
import { ErrorNote, PageHead, State, Tag, when } from "../components/ui";

const MODES = ["guided", "practice", "test"];
const rate = (n: number | null) => (n === null || n === undefined ? "—" : `${n}%`);

/** For supervisors: how the team is doing, which KC steps cause trouble, and which questions the KCs cannot answer. */
export default function Oversight() {
  const [tab, setTab] = useState<"team" | "academy" | "gaps">("team");
  return (
    <>
      <PageHead title="Team" subtitle="How trainees are doing, where they struggle, and what the Knowledge Center is missing." />
      <div className="segmented" role="tablist" aria-label="Team views" style={{ marginBottom: 20 }}>
        <button role="tab" aria-selected={tab === "team"} className={tab === "team" ? "on" : ""} onClick={() => setTab("team")}>Simulator</button>
        <button role="tab" aria-selected={tab === "academy"} className={tab === "academy" ? "on" : ""} onClick={() => setTab("academy")}>Academy</button>
        <button role="tab" aria-selected={tab === "gaps"} className={tab === "gaps" ? "on" : ""} onClick={() => setTab("gaps")}>Unanswered questions</button>
      </div>
      {tab === "team" ? <Progress /> : tab === "academy" ? <AcademyTeam /> : <Gaps />}
    </>
  );
}

function Progress() {
  const { data: d, error, loading, reload } = useApi("/sim/dashboard");
  const action = useAction();
  const [picked, setPicked] = useState<string[]>([]);
  const [scenario, setScenario] = useState("");
  const [mode, setMode] = useState("test");
  const [due, setDue] = useState("");

  async function assign(e: FormEvent) {
    e.preventDefault();
    const sid = scenario || d.scenarios[0]?.scenario_id;
    const r = await action.run("assign", () => api("/sim/assignments", { method: "POST", json: { usernames: picked, scenario_id: sid, mode, due_date: due || null } }));
    if (r) { toast(`Assigned to ${r.assignments.length} trainee${r.assignments.length === 1 ? "" : "s"}.`); setPicked([]); reload(); }
  }
  async function unassign(id: number) {
    await action.run("rm", () => api(`/sim/assignments/${id}`, { method: "DELETE" }));
    reload();
  }

  return (
    <State loading={loading} error={error ?? action.error}>
      {d && (
        <>
          <div className="stats">
            <div className="stat"><b>{d.totals.attempts}</b><span>finished attempts</span></div>
            <div className="stat"><b>{rate(d.totals.pass_rate)}</b><span>pass rate</span></div>
            <div className="stat"><b>{d.totals.trainees}</b><span>trainees</span></div>
            <div className="stat"><b>{d.totals.ready}</b><span>ready for live work</span></div>
          </div>
          <section className="panel flush">
            <header className="pad"><h2>By scenario</h2><a className="button" href="/api/sim/dashboard.csv" download>Export attempts (CSV)</a></header>
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Scenario</th><th>Attempts</th><th>Pass rate</th><th>Avg score</th><th>Avg time</th></tr></thead>
              <tbody>{d.scenarios.map((s: any) => (
                <tr key={s.scenario_id}>
                  <td><b>{s.title}</b> <span className="small muted">· {s.difficulty}</span></td>
                  <td className="mono">{s.attempts}</td>
                  <td>{s.pass_rate === null ? <span className="muted">—</span> : <div className="meter" role="img" aria-label={`${s.pass_rate}% pass rate`}><i style={{ width: `${s.pass_rate}%` }} /><span className="mono">{s.pass_rate}%</span></div>}</td>
                  <td className="mono">{s.avg_score ?? "—"}</td>
                  <td className="mono nowrap">{s.avg_minutes === null ? "—" : `${s.avg_minutes} min`}{s.target_minutes ? <span className="muted"> / {s.target_minutes}</span> : null}</td>
                </tr>
              ))}</tbody>
            </table></div>
          </section>
          <section className="panel flush">
            <header className="pad"><h2>KC steps people miss most</h2><span className="small muted">Where the KC or the training may need work</span></header>
            {d.missed_steps.length === 0 ? <div className="empty">No misses yet.</div> : (
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>KC step</th><th>What it asks</th><th>Missed</th></tr></thead>
                <tbody>{d.missed_steps.map((m: any) => (
                  <tr key={`${m.kc_id}-${m.step}`}>
                    <td className="mono nowrap">{m.kc_id.replace("KC-", "")} · {m.step}</td>
                    <td><b className="small">{m.label}</b><div className="small muted">{m.text}</div></td>
                    <td className="mono nowrap">{m.missed} of {m.seen} <span className="muted">({m.miss_rate}%)</span></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </section>
          <section className="panel flush">
            <header className="pad"><h2>Trainees</h2></header>
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Trainee</th><th>Cases cleared</th><th>Attempts</th><th>Avg score</th><th className="hide-sm">Weak steps</th><th className="hide-sm">Last active</th></tr></thead>
              <tbody>{d.trainees.map((t: any) => (
                <tr key={t.username}>
                  <td><b>{t.display_name}</b> {t.ready && <Tag tone="ok">Ready</Tag>}</td>
                  <td className="mono">{t.scenarios_done} of {t.scenarios_total}</td>
                  <td className="mono">{t.passed} passed of {t.attempts}</td>
                  <td className="mono">{t.avg_score ?? "—"}</td>
                  <td className="mono hide-sm">{t.weak_steps.length ? t.weak_steps.join(", ") : "—"}</td>
                  <td className="small hide-sm">{when(t.last_active)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          </section>
          <section className="panel">
            <header><h2>Assign an exercise</h2></header>
            <form className="assign" onSubmit={assign}>
              <fieldset><legend className="small muted">Trainees</legend>
                {d.trainees.map((t: any) => (
                  <label key={t.username} className="check small"><input type="checkbox" checked={picked.includes(t.username)} onChange={(e) => setPicked(e.target.checked ? [...picked, t.username] : picked.filter((u) => u !== t.username))} /> {t.display_name}</label>
                ))}
              </fieldset>
              <label className="small">Scenario<select value={scenario || d.scenarios[0]?.scenario_id} onChange={(e) => setScenario(e.target.value)}>{d.scenarios.map((s: any) => <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>)}</select></label>
              <label className="small">Mode<select value={mode} onChange={(e) => setMode(e.target.value)}>{MODES.map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
              <label className="small">Due<input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
              <button className="primary" disabled={!picked.length || action.busy === "assign"}>Assign</button>
            </form>
            {d.assignments.length > 0 && (
              <div className="table-wrap" tabIndex={0} style={{ marginTop: 16 }}><table>
                <thead><tr><th>Trainee</th><th>Exercise</th><th>Mode</th><th>Due</th><th>Status</th><th /></tr></thead>
                <tbody>{d.assignments.map((a: any) => (
                  <tr key={a.id}>
                    <td>{a.username}</td><td>{a.title}</td><td className="cap">{a.mode}</td><td className="mono">{a.due_date ?? "—"}</td>
                    <td>{a.done ? <Tag tone="ok">Done</Tag> : a.overdue ? <Tag tone="bad">Overdue</Tag> : <Tag tone="info">Open</Tag>}</td>
                    <td className="right"><button className="tiny" onClick={() => unassign(a.id)}>Remove</button></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </section>
        </>
      )}
    </State>
  );
}

function Gaps() {
  const [all, setAll] = useState(false);
  const { data, error, loading, reload } = useApi(`/chat/gaps${all ? "?handled=true" : ""}`);
  const action = useAction();
  async function mark(key: string, handled: boolean) {
    const r = await action.run(key, () => api("/chat/gaps/handled", { method: "POST", json: { key, handled } }));
    if (r) reload();
  }
  return (
    <section className="panel flush">
      <header className="pad">
        <h2>Questions the KCs could not answer</h2>
        <label className="check small"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Include handled</label>
      </header>
      <p className="small muted pad" style={{ margin: "0 24px 12px" }}>Each row is a question trainees asked that no approved KC covered. The ones asked most often show which article to write or fix first.</p>
      <ErrorNote error={action.error} />
      <State loading={loading} error={error} empty={data && !data.gaps.length} emptyText="No unanswered questions. The KCs have covered everything asked so far.">
        {data && data.gaps.length > 0 && (
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Question</th><th>Asked</th><th>By</th><th>Last asked</th><th /></tr></thead>
            <tbody>{data.gaps.map((g: any) => (
              <tr key={g.key}>
                <td>{g.question}</td><td className="mono">{g.asked}×</td><td className="mono">{g.people} {g.people === 1 ? "person" : "people"}</td>
                <td className="small nowrap">{when(g.last_asked)}</td>
                <td className="right">{g.handled ? <button className="tiny" onClick={() => mark(g.key, false)}>Reopen</button> : <button className="tiny" disabled={action.busy === g.key} onClick={() => mark(g.key, true)}>Mark handled</button>}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </State>
    </section>
  );
}
