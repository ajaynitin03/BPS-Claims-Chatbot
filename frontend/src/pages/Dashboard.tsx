import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, toast, useAction, useApi } from "../api";
import { FlowChart, Meters, StationLoad } from "../components/Charts";
import { CountUp, ErrorNote, label, PageHead, pretty, State, Tag, useAppContext, when } from "../components/ui";

export default function Dashboard() {
  const { meta, user, refreshCounts } = useAppContext();
  const { data: d, error, loading, reload } = useApi("/dashboard");
  if (!d) return <State loading={loading} error={error} />;
  const names = Object.fromEntries((meta?.scenarios ?? []).map((s: any) => [s.scenario_id, s.name]));
  const figures: [string, number, string, string, string][] = [
    ["Waiting to be checked", d.awaiting_processing, "Files not yet evaluated", "/applications?status=NEW", "plain"],
    ["Fast-tracked", d.fast_track_pass, "Passed the express gate", "/applications?status=SIMULATED_FAST_TRACK_PASS", "pass"],
    ["Ready to decide", d.ready_for_underwriter, "With an underwriter", "/applications?status=READY_FOR_UNDERWRITER", "ready"],
    ["Referred", d.human_review, "Need a person to review", "/reviews", "review"],
    ["Second signature", d.pending_approvals, "Waiting for another approver", "/reviews", "decline"],
    ["Awaiting evidence", d.awaiting_evidence, "Information requested", "/applications?status=INFORMATION_REQUESTED", "evidence"],
  ];
  const today = new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
  return (
    <>
      <PageHead eyebrow={`${today} · figures calculated from the database`} title={`Good ${greeting()}, ${user?.display_name.split(" ")[0]}.`}>
        <BatchButton waiting={d.awaiting_processing} onDone={() => { reload(); refreshCounts(); }} />
      </PageHead>

      <section className="ledger" aria-label="Work at a glance">
        {figures.map(([title, n, sub, to, colour], i) => (
          <Link className={`figure rise ${colour}`} style={{ ["--i" as any]: i }} to={to} key={title}>
            <strong><CountUp value={n} /></strong><b>{title}</b><small>{sub}</small>
          </Link>
        ))}
      </section>

      <div className="cols charts">
        <div className="panel rise" style={{ ["--i" as any]: 1 }}>
          <header><h2>Where files end up</h2><span className="small muted">{d.total_applications} applications</span></header>
          <FlowChart flow={d.flow} />
        </div>
        <div className="panel rise" style={{ ["--i" as any]: 2 }}>
          <header><h2>Where files are held</h2><span className="small muted">Latest run per file, by check number</span></header>
          <StationLoad stations={d.stations} names={names} />
        </div>
      </div>

      <div className="cols">
        <div className="panel">
          <header><h2>Evidence follow-up</h2><Link to="/reviews" className="small">Open queue →</Link></header>
          <Meters items={[{ name: "On track", value: d.evidence_sla.on_track, cls: "pass" }, { name: "Reminder due", value: d.evidence_sla.reminder_due, cls: "review" }, { name: "Overdue", value: d.evidence_sla.overdue, cls: "decline" }]} />
          <h3>Age of open files (days)</h3>
          <Meters items={Object.entries<number>(d.ageing).map(([name, value]) => ({ name, value, cls: "ready" }))} />
        </div>
        <div className="panel">
          <header><h2>AI service</h2><span className={`tag ${d.ai.status.mode === "gemini" && d.ai.status.gemini_available ? "pass" : "idle"}`}><b aria-hidden>•</b>{d.ai.status.mode === "gemini" ? "Gemini" : "Local mode"}</span></header>
          <p className="small">{d.ai.status.message}</p>
          <dl className="kv small">
            <dt>Model</dt><dd className="mono">{d.ai.status.model}</dd>
            <dt>Configured keys</dt><dd>{d.ai.status.configured_keys}</dd>
            <dt>AI operations</dt><dd>{d.ai.runs} ({d.ai.cached} from cache)</dd>
            <dt>External API calls</dt><dd>{d.ai.external_calls}</dd>
            {d.ai.status.mode === "gemini" && d.ai.status.projects.map((p: any) => (
              <Fragment key={p.project_group}>
                <dt>Quota used today</dt>
                <dd>{p.daily_exhausted ? "Used up (Google)" : `${p.requests_today} of ${p.daily_budget}`}</dd>
              </Fragment>))}
            {d.ai.status.mode === "gemini" && (<><dt>Pace</dt><dd>1 request every {d.ai.status.min_interval_seconds} s</dd></>)}
            {d.ai.status.last_error && (<><dt>Last error</dt><dd>{d.ai.status.last_error}</dd></>)}
          </dl>
          <h3>Claims triage · {d.total_claims} claims</h3>
          <div className="row">{Object.entries<number>(d.claims_by_status).map(([s, n]) => <Tag key={s} value={s} text={`${pretty(s)} ${n}`} />)}</div>
        </div>
      </div>

      <div className="panel">
        <header><h2>Recent activity</h2><Link to="/audit" className="small">Audit log →</Link></header>
        <State empty={!d.recent_activity.length}>
          <div className="table-wrap" tabIndex={0}><table><tbody>
            {d.recent_activity.map((a: any) => <tr key={a.id}><td className="small muted">{when(a.created_at)}</td><td>{a.actor}</td><td>{label(a.action).toLowerCase()}</td><td className="mono">{a.entity_ref}</td></tr>)}
          </tbody></table></div>
        </State>
      </div>
    </>
  );
}

const greeting = () => { const h = new Date().getHours(); return h < 12 ? "morning" : h < 18 ? "afternoon" : "evening"; };

/** Runs the persisted background job that evaluates every waiting file (demo cases are left alone). */
function BatchButton({ waiting, onDone }: { waiting: number; onDone: () => void }) {
  const [job, setJob] = useState<any>(null);
  const { busy, error, run } = useAction();
  const active = job && ["queued", "running"].includes(job.status);
  useEffect(() => {
    if (!active) return;
    const t = setTimeout(async () => {
      const next = await api(`/jobs/${job.id}`).catch(() => null);
      if (!next) return;
      setJob(next);
      if (next.status === "succeeded") { toast(`${next.result.processed} files checked.`); onDone(); }
    }, 500);
    return () => clearTimeout(t);
  }, [job, active, onDone]);
  return (
    <div style={{ minWidth: 220 }}>
      <button className="primary" disabled={!!busy || active || !waiting} onClick={async () => { const j = await run("b", () => api("/jobs/batch-evaluate", { method: "POST" })); if (j) setJob(j); }}>
        {active ? `Checking ${job.progress} of ${job.total || "…"}` : "Check all waiting files"}
      </button>
      {active && <div className="progress"><i style={{ width: `${job.total ? (job.progress / job.total) * 100 : 4}%` }} /></div>}
      {job?.status === "failed" && <div className="notice error small">Batch job failed: {job.error}</div>}
      <ErrorNote error={error} />
    </div>
  );
}
