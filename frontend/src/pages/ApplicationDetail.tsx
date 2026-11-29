import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { CheckRegister } from "../components/CheckRegister";
import { AdvisoryCard, ApprovalCard, Copilot, Documents, ReviewForm, ReviewHistory, SummaryCard, UploadForm } from "../components/shared";
import { Timeline } from "../components/Timeline";
import { ErrorNote, formatValue, KeyValues, label, pretty, State, Tabs, Tag, tone, useAppContext, when } from "../components/ui";

type Tab = "route" | "file" | "documents" | "whatif" | "duplicates" | "copilot" | "review";

export default function ApplicationDetail() {
  const { number } = useParams();
  const { meta, refreshCounts } = useAppContext();
  const { data: a, error, loading, reload } = useApi(`/applications/${number}`);
  const [tab, setTab] = useState<Tab>("route");
  const [playRun, setPlayRun] = useState(0); // id of the run whose journey should be animated
  const [moving, setMoving] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [replay, setReplay] = useState<any>(null);
  const action = useAction();
  useEffect(() => { setTab("route"); setReplay(null); setPlayRun(0); setOpen(null); setMoving(false); }, [number]);
  const arrived = useCallback(() => setMoving(false), []);
  useEffect(() => { // safety net: never leave the screen waiting if the animation cannot run
    if (!moving) return;
    const t = setTimeout(() => setMoving(false), 12000);
    return () => clearTimeout(t);
  }, [moving]);

  if (!a || a.application_number !== number) return <State loading={loading} error={error} />;
  const run = a.latest_run;
  const closed = a.status.startsWith("HUMAN_APPROVED") || a.status.startsWith("HUMAN_DECLINED");
  const changed = () => { reload(); refreshCounts(); };
  const checks: [string, string[], string][] = [
    ["Missing fields", a.checks.missing_fields, "evidence"], ["Missing documents", a.checks.missing_documents, "evidence"],
    ["Illegible documents", a.checks.illegible_documents, "evidence"], ["Expired or unsigned", a.checks.expired_or_unsigned, "evidence"],
    ["Coverage to clarify", a.checks.coverage_issues, "evidence"], ["Contradictions", a.checks.contradictions, "review"],
    ["Possible duplicates", a.checks.duplicates, "review"], ["Referral / eligibility", a.checks.referral_triggers, "review"],
  ];
  const issues = checks.filter(([, items]) => items.length);

  async function execute() {
    const r = await action.run("run", () => api(`/applications/${number}/run`, { method: "POST" }));
    if (r) { setReplay(null); setTab("route"); setOpen(null); setMoving(true); setPlayRun((r as any).id); changed(); }
  }
  const select = (id: string) => {
    setOpen(id);
    setTimeout(() => document.getElementById(`stop-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
  };
  const stampStatus = a.status === "NEW" ? null : closed || a.status === "PENDING_SECOND_APPROVAL" || a.status === "INFORMATION_REQUESTED" ? a.status : run?.final_status ?? a.status;

  const tabs: { id: Tab; label: string }[] = [
    { id: "route", label: "Checks" }, { id: "file", label: "The file" }, { id: "documents", label: `Documents (${a.documents.length})` },
    { id: "whatif", label: "What-if" }, ...(a.checks.duplicates.length ? [{ id: "duplicates" as Tab, label: `Duplicates (${a.checks.duplicates.length})` }] : []),
    { id: "copilot", label: "Ask" }, { id: "review", label: a.pending_approval ? "Review ●" : "Review & history" },
  ];

  return (
    <>
      <div className="eyebrow"><Link to="/applications">← Applications</Link> · {a.product_name} · <Link to={`/assistant?case=${a.application_number}`}>Ask the assistant about this case →</Link></div>
      <section className="dossier">
        <div className="dossier-main">
          <h1>{a.applicant.name}</h1>
          <div className="row small" style={{ margin: "10px 0 16px" }}>
            <strong className="mono">{a.application_number}</strong><Tag value={moving ? "NEW" : a.status} text={moving ? "Checking…" : undefined} />
            <span className="muted">data v{a.version} · {a.priority} priority · {a.age_days}d old</span>
          </div>
          <div className="row">
            <button className="primary" disabled={!!action.busy || closed || !!a.pending_approval || moving} onClick={execute}>{action.busy === "run" || moving ? "Running…" : run ? "Run the checks again" : "Run underwriting checks"}</button>
            {run && <button disabled={!!action.busy} onClick={async () => { const r = await action.run("replay", () => api(`/runs/${run.id}/replay`, { method: "POST" })); if (r) setReplay(r); }}>Verify reproducibility</button>}
          </div>
        </div>
        <div className={`verdict ${stampStatus && !moving ? tone(stampStatus) : ""}`}>
          <span>Latest result</span>
          <strong key={`${stampStatus}-${playRun}-${moving}`}>{moving ? "Checking…" : stampStatus ? pretty(stampStatus) : "Not yet checked"}</strong>
          {stampStatus && !moving && <small>Simulated, not a decision</small>}
          {run && <small className="mono">run #{run.id} · rules v{run.rule_config.version} · {run.rule_config.hash.slice(0, 8)}</small>}
        </div>
      </section>
      <ErrorNote error={action.error ?? error} />
      {replay && <div className={`notice ${replay.reproducible ? "ok" : "error"}`}>{replay.reproducible
        ? `Run #${replay.run_id} reproduced exactly from its stored inputs and rule snapshot ${replay.rule_config_hash.slice(0, 12)}.`
        : `Replay differs in ${replay.differences.length} place(s).`}</div>}
      {run && !a.run_is_current && <div className="notice warn">Evidence or data changed after run #{run.id}. The results below are historical — re-run the workflow.</div>}
      {a.pending_approval && <ApprovalCard approval={a.pending_approval} onDone={changed} />}
      {issues.length > 0 && !moving && (
        <div className="checks" aria-label="Items needing attention">
          {issues.map(([title, items, cls], i) => (
            <div className={`check-card ${cls} rise`} style={{ ["--i" as any]: i }} key={title}><b>{title}</b>{items.map((x) => <div key={x}>{label(x)}</div>)}</div>
          ))}
        </div>
      )}

      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {/* panels stay mounted so answers and summaries survive tab switches */}
      <div hidden={tab !== "route"} className="tab-panel">
        <CheckRegister executions={run?.executions ?? null} terminatedEarly={run?.terminated_early} finalStatus={run?.final_status} play={run?.id === playRun ? playRun : 0} selected={open} onSelect={run ? select : undefined} onDone={arrived} />
        <div style={{ visibility: moving ? "hidden" : "visible" }}>
          <Timeline applicationNumber={a.application_number} run={run} catalogue={a.catalogue} open={open} onOpen={setOpen} />
        </div>
      </div>
      <div hidden={tab !== "file"} className="tab-panel">
        <SummaryCard key={number} url={`/applications/${number}/summary`} />
        <div className="cols">
          <div className="panel"><header><h2>Applicant</h2><span className="tag plain idle">User supplied · synthetic</span></header><KeyValues data={a.applicant} /></div>
          <div className="panel"><header><h2>Application</h2><span className="tag plain idle">User supplied</span></header>
            {Object.entries<any>(a.data).map(([section, values]) => <div key={section}><h3>{label(section)}</h3><KeyValues data={values} /></div>)}
          </div>
        </div>
        <CorrectField number={a.application_number} onDone={changed} />
      </div>
      <div hidden={tab !== "documents"} className="tab-panel">
        <div className="panel">
          <header><h2>Add supporting document</h2><span className="small muted">Required: {a.checks.required_documents.map(label).join(", ")}</span></header>
          <UploadForm key={number} url={`/applications/${number}/documents`} docTypes={meta?.products.find((p: any) => p.product_line === a.product_line)?.required_documents ?? []} onDone={changed} />
        </div>
        <Documents documents={a.documents} onChanged={changed} />
      </div>
      {tab === "whatif" && <div className="tab-panel"><WhatIf key={number} application={a} /></div>}
      {tab === "duplicates" && <div className="tab-panel"><Duplicates number={a.application_number} /></div>}
      <div hidden={tab !== "copilot"} className="tab-panel">
        <Copilot key={number} applicationNumber={a.application_number} suggestions={[
          "What documents are missing from this application?", "Summarise this applicant's file",
          "Why was this application referred or pending?", "Explain scenario 14", "Which evidence supports this case summary?"]} />
      </div>
      <div hidden={tab !== "review"} className="tab-panel">
        <div className="cols">
          <div className="panel">
            <header><h2>Human review</h2></header>
            {a.authority && (
              <div className="notice small">
                Approve needs authority level {a.authority.approve_simulated.level}{a.authority.approve_simulated.two_person ? " and a second approver" : ""}.
                {" "}Decline needs level {a.authority.decline_simulated.level}{a.authority.decline_simulated.two_person ? " and a second approver" : ""}.
              </div>
            )}
            <ReviewForm key={number} url={`/applications/${number}/review`} onDone={changed} actions={[
              ["request_information", "Request missing information"], ["approve_simulated", "Approve (simulated)"],
              ["decline_simulated", "Decline (simulated)"], ["add_note", "Add note"], ["reopen", "Reopen (supervisor)"]]} />
          </div>
          <div className="panel">
            <header><h2>Decisions</h2></header>
            <State empty={!a.decisions.length}>
              <table><tbody>{a.decisions.map((d: any) => (
                <tr key={d.id}><td className="small muted">{when(d.created_at)}<br />{d.source} · {d.decided_by}</td><td><Tag value={d.decision} /><div className="small">{d.rationale}</div></td></tr>
              ))}</tbody></table>
            </State>
            {a.evidence_requests.length > 0 && (<>
              <h3>Evidence requests</h3>
              {a.evidence_requests.map((e: any) => <div key={e.id} className="small row"><Tag value={e.state} text={label(e.state)} /> due {e.due_date} · {e.items.map(label).join(", ")}</div>)}
            </>)}
            <h3>Run history</h3>
            <table><tbody>{a.runs.map((r: any) => (
              <tr key={r.id}><td className="mono">#{r.id}</td><td><Tag value={r.final_status} /></td><td className="small muted">data v{r.application_version} · rules {r.rule_hash} · {when(r.started_at)}</td></tr>
            ))}</tbody></table>
          </div>
        </div>
        <AdvisoryCard key={number} number={a.application_number} />
        <div className="panel"><header><h2>Human actions</h2><Link className="small" to={`/audit?entity_ref=${a.application_number}`}>Full audit trail →</Link></header><ReviewHistory reviews={a.reviews} /></div>
      </div>
    </>
  );
}

/** Live "what would happen if" — runs the real engine on a copy; nothing is saved. */
function WhatIf({ application }: { application: any }) {
  const [changes, setChanges] = useState<Record<string, string>>({});
  const [dropped, setDropped] = useState<string[]>([]);
  const [consistent, setConsistent] = useState(true);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const fields: any[] = application.form_fields;

  useEffect(() => {
    const timer = setTimeout(() => {
      const typed = Object.fromEntries(Object.entries(changes).map(([path, v]) => {
        const type = fields.find((f) => f.path === path)?.type;
        return [path, v === "" ? null : type === "number" ? Number(v) : type === "boolean" ? v === "true" : v];
      }));
      api(`/applications/${application.application_number}/simulate`, { method: "POST", json: { changes: typed, ignore_documents: dropped, assume_documents_consistent: consistent } })
        .then((r) => { setResult(r); setError(null); }).catch((e) => setError(e.message));
    }, 280);
    return () => clearTimeout(timer);
  }, [changes, dropped, consistent, application, fields]);

  const current = (path: string) => { const [s, k] = path.split("."); const v = application.data?.[s]?.[k]; return v === undefined ? "" : String(v); };
  const docTypes: string[] = [...new Set<string>(application.documents.map((d: any) => d.doc_type))];
  return (
    <div className="cols wide">
      <div>
        <div className="notice warn small"><strong>Simulation only.</strong> The real engine runs on a copy of this file. Nothing is saved, audited or decided.</div>
        <CheckRegister executions={result?.executions ?? null} terminatedEarly={result?.terminated_early} finalStatus={result?.final_status} play={0} compact />
        {result && <div className="panel"><div className="row"><span>Would arrive at</span><Tag value={result.final_status} /></div>
          <ul className="tight small">{result.executions.filter((e: any) => ["REFER", "PENDING_EVIDENCE", "FAIL"].includes(e.outcome) && e.scenario_id !== "S01").map((e: any) => <li key={e.scenario_id}><strong>{e.scenario_id}</strong> {e.reason}</li>)}
            {result.terminated_early && <li>{result.termination_reason}</li>}</ul></div>}
        <ErrorNote error={error} />
      </div>
      <div className="panel">
        <header><h2>Change the facts</h2><button className="tiny" onClick={() => { setChanges({}); setDropped([]); }}>Reset</button></header>
        <div className="stack">
          {fields.map((f) => {
            const value = changes[f.path] ?? current(f.path);
            const set = (v: string) => setChanges({ ...changes, [f.path]: v });
            const isMoney = f.type === "number" && Number(current(f.path)) >= 10000;
            return (
              <label className="field" key={f.path}>{f.label}{changes[f.path] !== undefined && changes[f.path] !== current(f.path) ? " · changed" : ""}
                {f.type === "select" || f.type === "boolean" ? (
                  <select value={value} onChange={(e) => set(e.target.value)}>
                    <option value="">— missing —</option>
                    {(f.type === "boolean" ? ["true", "false"] : f.options).map((o: string) => <option key={o} value={o}>{o === "true" ? "Yes" : o === "false" ? "No" : label(o)}</option>)}
                  </select>
                ) : (<>
                  <input type={f.type === "number" ? "number" : "text"} value={value} onChange={(e) => set(e.target.value)} />
                  {isMoney && <input type="range" min={0} max={Math.max(2_000_000, Number(current(f.path)) * 2)} step={5000} value={Number(value) || 0} onChange={(e) => set(e.target.value)} aria-label={`${f.label} slider`} />}
                </>)}
              </label>
            );
          })}
        </div>
        <h3>Documents</h3>
        {docTypes.map((t) => <label className="check" key={t}><input type="checkbox" checked={!dropped.includes(t)} onChange={(e) => setDropped(e.target.checked ? dropped.filter((x) => x !== t) : [...dropped, t])} /> {label(t)} supplied</label>)}
        <label className="check" style={{ marginTop: 10 }}><input type="checkbox" checked={consistent} onChange={(e) => setConsistent(e.target.checked)} /> Assume documents match the changed values</label>
      </div>
    </div>
  );
}

function Duplicates({ number }: { number: string }) {
  const { data, error, loading } = useApi(`/applications/${number}/duplicates`);
  return (
    <State loading={loading} error={error} empty={data && !data.pairs.length}>
      {data?.pairs.map((p: any) => (
        <div className="panel" key={p.application_number}>
          <header><h2><span className="tag plain review">{p.kind} duplicate</span> vs <Link to={`/applications/${p.application_number}`}>{p.application_number}</Link></h2><span className="small muted">Highlighted rows differ</span></header>
          <div className="table-wrap" tabIndex={0}><table className="diff">
            <thead><tr><th>Field</th><th>This file</th><th>{p.application_number}</th></tr></thead>
            <tbody>{p.fields.map((f: any) => <tr key={f.field}><td className="muted">{label(f.field)}</td><td className={f.same ? "" : "diff-no"}>{formatValue(f.this)}</td><td className={f.same ? "" : "diff-no"}>{formatValue(f.other)}</td></tr>)}</tbody>
          </table></div>
        </div>
      ))}
    </State>
  );
}

function CorrectField({ number, onDone }: { number: string; onDone: () => void }) {
  const [path, setPath] = useState("");
  const [value, setValue] = useState("");
  const [comment, setComment] = useState("");
  const { busy, error, run } = useAction();
  const parsed = () => value === "true" ? true : value === "false" ? false : value !== "" && !isNaN(Number(value)) && !path.includes("postal") ? Number(value) : value;
  return (
    <form className="panel" onSubmit={async (e) => {
      e.preventDefault();
      const r = await run("c", () => api(`/applications/${number}/fields`, { method: "PATCH", json: { path, value: parsed(), reason_code: "R00", comment } }));
      if (r) { setPath(""); setValue(""); setComment(""); onDone(); }
    }}>
      <header><h2>Correct a structured field</h2></header>
      <div className="row">
        <input placeholder="e.g. risk.annual_mileage" value={path} onChange={(e) => setPath(e.target.value)} aria-label="Field path" />
        <input placeholder="New value" value={value} onChange={(e) => setValue(e.target.value)} aria-label="New value" />
        <input placeholder="Reason (required)" value={comment} onChange={(e) => setComment(e.target.value)} aria-label="Correction reason" style={{ flex: 1 }} />
        <button disabled={!!busy || !path || comment.length < 3}>Save correction</button>
      </div>
      <ErrorNote error={error} />
    </form>
  );
}
