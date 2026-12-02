import { Fragment, useState } from "react";
import { api, useApi } from "../api";
import { ErrorNote, State, Tag, when } from "./ui";
import { mmss } from "../pages/Academy";

const tone = (level: number) => (level === 5 ? "ok" : level === 0 ? "neutral" : "info") as "ok" | "neutral" | "info";

/** Supervisor view of the Academy: who is where, what people get wrong, and where they stop watching. */
export default function AcademyTeam() {
  const { data: t, error, loading } = useApi("/academy/team");
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  async function show(username: string) {
    if (open === username) { setOpen(null); return; }
    setOpen(username); setDetail(null);
    try { setDetail(await api(`/academy/team/learner/${encodeURIComponent(username)}`)); setErr(null); } catch (e) { setErr((e as Error).message); }
  }
  const top = Math.max(1, ...(t?.funnel ?? []).map((f: any) => f.count));
  const maxReach = Math.max(1, ...(t?.chapters_reached ?? []).map((c: any) => c.reached));
  return (
    <State loading={loading} error={error}>
      {t && (
        <>
          <div className="kpis">
            <div className="kpi"><b>{t.learners}</b><span>learners</span></div>
            <div className="kpi"><b>{t.certificates}</b><span>certified</span></div>
            <div className="kpi"><b>{t.average_final ?? "—"}{t.average_final != null && "%"}</b><span>average final score</span></div>
            <div className="kpi"><b>{t.pass_rate_final ?? "—"}{t.pass_rate_final != null && "%"}</b><span>final attempts passed</span></div>
            <div className="kpi"><b>{t.attention.length}</b><span>need a nudge</span></div>
          </div>

          <section className="panel" style={{ marginTop: 16 }}>
            <header className="between-head"><h2>Where everyone is</h2><a className="button" href="/api/academy/team.csv">Export CSV</a></header>
            <ol className="funnel">
              {t.funnel.map((f: any) => <li key={f.label}><span>{f.label}</span><div className="bar"><i style={{ width: `${Math.round(100 * f.count / top)}%` }} /></div><b>{f.count}</b></li>)}
            </ol>
          </section>

          <section className="panel flush" style={{ marginTop: 16 }}>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Learner</th><th>Status</th><th>Video</th><th>Check</th><th>Practice</th><th>Final</th><th>Last active</th></tr></thead>
                <tbody>
                  {t.rows.map((r: any) => (
                    <Fragment key={r.username}>
                      <tr className="clickable" tabIndex={0} onClick={() => show(r.username)} onKeyDown={(e) => { if (e.key === "Enter") void show(r.username); }} aria-expanded={open === r.username}>
                        <td><b>{r.name}</b><br /><small>{r.role}</small></td>
                        <td><Tag tone={tone(r.level)}>{r.status}</Tag>{r.needs_attention && <> <Tag tone="warn">Needs a nudge</Tag></>}</td>
                        <td>{r.video_percent}%</td>
                        <td>{r.check_best != null ? `${r.check_best}%` : "—"}</td>
                        <td>{r.practice_done}/{r.practice_total}</td>
                        <td>{r.final_best != null ? `${r.final_best}%` : "—"}{r.final_attempts ? <small> ({r.final_attempts})</small> : null}</td>
                        <td>{r.last_activity ? when(r.last_activity) : "—"}{r.days_idle != null && r.days_idle >= 3 ? <small> · {r.days_idle}d ago</small> : null}</td>
                      </tr>
                      {open === r.username && (
                        <tr key={`${r.username}-d`} className="detail"><td colSpan={7}>
                          <ErrorNote error={err} />
                          {!detail ? "Loading…" : (
                            <div className="learner-detail">
                              <div><h3>Attempts</h3>{detail.attempts.length ? <ul>{detail.attempts.map((a: any) => <li key={a.ref}>{a.kind === "final" ? "Final" : "Check"}: {a.score}% {a.passed ? <Tag tone="ok">Passed</Tag> : <Tag tone="warn">Not passed</Tag>} <small>{when(a.finished_at)}</small></li>)}</ul> : <p className="fine">No assessments taken yet.</p>}</div>
                              <div><h3>Keeps getting wrong</h3>{detail.weak_questions.length ? <ul>{detail.weak_questions.map((w: any) => <li key={w.id}>{w.text} <small>({w.times_wrong}×{w.kc_steps.length ? `, KC step ${w.kc_steps.join(", ")}` : ""})</small></li>)}</ul> : <p className="fine">Nothing yet.</p>}</div>
                            </div>
                          )}
                        </td></tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="two-col" style={{ marginTop: 16 }}>
            <section className="panel">
              <h2>Questions people miss most</h2>
              {t.most_missed.length === 0 ? <p className="fine">Not enough assessments yet.</p> : (
                <ol className="review">
                  {t.most_missed.map((m: any) => (
                    <li key={m.id}><b>{m.text}</b><p className="fine">{m.wrong_percent}% wrong ({m.wrong} of {m.asked}) · {m.stage}{m.kc_steps.length ? ` · KC step ${m.kc_steps.join(", ")}` : ""}</p><p className="good">Right answer: {m.right_answer}</p></li>
                  ))}
                </ol>
              )}
            </section>
            <section className="panel">
              <h2>Accuracy by stage</h2>
              {t.stages.length === 0 ? <p className="fine">Not enough assessments yet.</p> : (
                <ul className="stagebars">{t.stages.map((s: any) => <li key={s.stage}><span>{s.stage}</span><div className="bar"><i style={{ width: `${s.percent}%` }} /></div><small>{s.percent}%</small></li>)}</ul>
              )}
              <h2 style={{ marginTop: 20 }}>Where people stop watching</h2>
              <ul className="stagebars reach">
                {t.chapters_reached.map((c: any) => <li key={c.start}><span>{mmss(c.start)} {c.title}</span><div className="bar"><i style={{ width: `${Math.round(100 * c.reached / maxReach)}%` }} /></div><small>{c.reached}</small></li>)}
              </ul>
            </section>
          </div>
        </>
      )}
    </State>
  );
}
