import { useEffect, useState } from "react";
import { api, useAction } from "../api";
import { ErrorNote, formatValue, label, Tag, when } from "./ui";

const SKIPPED = ["SKIPPED_EARLY_TERMINATION", "NOT_REACHED"];

/** The same run as a list, with the rule, inputs and evidence behind every result. */
export function Timeline({ applicationNumber, run, catalogue, open, onOpen }: {
  applicationNumber: string; run: any; catalogue: any[]; open: string | null; onOpen: (id: string | null) => void;
}) {
  const [explanations, setExplanations] = useState<Record<string, any>>({});
  const { busy, error, run: act } = useAction();
  useEffect(() => setExplanations({}), [run?.id]);

  const rows = run ? run.executions : catalogue.map((c) => ({ ...c, scenario_name: c.name, outcome: "PENDING", reason: c.purpose }));
  const lastExecuted = run?.executions.filter((e: any) => !SKIPPED.includes(e.outcome)).at(-1)?.scenario_id;

  async function explain(sid: string) {
    const r = await act(sid, () => api(`/applications/${applicationNumber}/scenarios/${sid}/explain`, { method: "POST" }));
    if (r) setExplanations((x) => ({ ...x, [sid]: r }));
  }

  return (
    <>
      <ErrorNote error={error} />
      <ol className="timetable">
        {rows.map((e: any, i: number) => {
          const skipped = SKIPPED.includes(e.outcome);
          const pending = e.outcome === "PENDING";
          const gate = e.scenario_id === "S01" && e.outcome === "FAIL";
          const expanded = open === e.scenario_id && run && !skipped;
          return (
            <li key={e.scenario_id} className="rise" style={{ ["--i" as any]: Math.min(i, 10) }}>
              <div className={`stop ${skipped || pending ? "skipped" : ""}`}>
                <div className="node" aria-hidden>{e.sequence}</div>
                <div className={`stop-card ${expanded ? "open" : ""}`} id={`stop-${e.scenario_id}`}>
                  <button className="stop-head" aria-expanded={!!expanded} onClick={() => onOpen(expanded ? null : e.scenario_id)}>
                    <strong><span className="mono muted">{e.scenario_id}</span> {e.scenario_name}</strong>
                    <span className="row">
                      {e.human_review_required && <span className="tag plain review">Human review</span>}
                      {pending ? <span className="tag plain idle">Not yet run</span>
                        : gate ? <span className="tag plain idle">Fast track not met · not adverse</span>
                        : <Tag value={e.outcome} />}
                    </span>
                  </button>
                  <div className="stop-reason">
                    {e.reason}
                    {e.rule_id && <div className="small muted mono">{e.rule_id} v{e.rule_version} → {e.next_destination}</div>}
                  </div>
                  {expanded && (
                    <div className="stop-detail">
                      <dl className="kv small">
                        <dt>Executed</dt><dd>{when(e.executed_at)} ({e.duration_ms} ms)</dd>
                        <dt>Extraction confidence</dt><dd>{e.confidence != null ? `${Math.round(e.confidence * 100)}% (lowest field)` : "n/a"}</dd>
                        <dt>Missing information</dt><dd>{formatValue(e.missing_information)}</dd>
                        <dt>Evidence</dt>
                        <dd>{e.evidence.length ? e.evidence.map((v: any, j: number) => (
                          <div key={j}>{v.type === "finding" ? `Finding: ${v.detail}` : `${label(v.doc_type)}: ${v.ref ?? "not submitted"}`}</div>
                        )) : "application data only"}</dd>
                        <dt>Inputs evaluated</dt>
                        <dd>{Object.entries(e.inputs_evaluated).map(([k, v]) => <div key={k}><code>{k}</code> = {formatValue(v)}</div>)}</dd>
                      </dl>
                      <div style={{ marginTop: 10 }}><button className="tiny" disabled={!!busy} onClick={() => explain(e.scenario_id)}>{busy === e.scenario_id ? "Explaining…" : "Explain in plain English"}</button></div>
                      {explanations[e.scenario_id] && (
                        <div className="notice small" style={{ marginTop: 10, marginBottom: 0 }}>
                          <div className="muted">{explanations[e.scenario_id].provider === "gemini" ? "AI explanation" : "Template explanation (no LLM)"} — the rule result above is authoritative.</div>
                          {explanations[e.scenario_id].answer}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
              {run?.terminated_early && e.scenario_id === lastExecuted && <div className="halt" role="status">Stopped here. {run.termination_reason}</div>}
            </li>
          );
        })}
      </ol>
    </>
  );
}
