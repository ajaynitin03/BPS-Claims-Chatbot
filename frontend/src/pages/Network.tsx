import { useState } from "react";
import { useApi } from "../api";
import { CheckRegister } from "../components/CheckRegister";
import { PageHead, pretty, State, Tag } from "../components/ui";

const condition = (c: any): string => {
  if (!c) return "otherwise";
  if (c.all) return c.all.map(condition).join(" AND ");
  if (c.any) return `(${c.any.map(condition).join(" OR ")})`;
  if (c.not) return `NOT (${condition(c.not)})`;
  const value = c.value_fact ?? (c.value !== undefined ? JSON.stringify(c.value) : "");
  const ops: Record<string, string> = { eq: "=", ne: "≠", gt: ">", gte: "≥", lt: "<", lte: "≤", empty: "is empty", not_empty: "is not empty", is_true: "is true", is_false: "is false", in: "in", not_in: "not in", contains: "contains", exists: "exists", missing: "is missing" };
  return `${c.fact.replace("derived.", "")} ${ops[c.op] ?? c.op} ${value}`.trim();
};

/** The live configuration: what the engine will actually do. */
export default function Network() {
  const { data: r, error, loading } = useApi("/rules");
  const system = useApi("/system");
  const [selected, setSelected] = useState("S01");
  if (!r) return <State loading={loading} error={error} />;
  const s = r.scenarios.find((x: any) => x.id === selected);
  const drift = r.consistency.filter((f: any) => !f.present);
  const route = r.scenarios.map((x: any) => ({ scenario_id: x.id, sequence: x.sequence, scenario_name: x.name, outcome: "PENDING", reason: x.purpose }));
  return (
    <>
      <PageHead eyebrow={<>Rules v{r.version} · effective {r.effective_date} · hash <span className="mono">{r.hash.slice(0, 12)}</span></>} title="The rules" />
      <div className="notice">This page is read from the YAML configuration at runtime. Edit the files and restart to change a rule, with no code change. Choose a check to see its rules.</div>
      <CheckRegister executions={null} play={0} selected={selected} onSelect={setSelected} />
      <div className="cols wide">
        <div className="panel" key={selected}>
          <header><h2><span className="mono">{s.id}</span> {s.name}</h2><span className="row">{s.applies_to.map((p: string) => <span key={p} className="tag plain idle">{p}</span>)}</span></header>
          <p>{s.purpose}</p>
          <div className="table-wrap" tabIndex={0}><table className="small">
            <thead><tr><th>Rule</th><th>When</th><th>Outcome</th></tr></thead>
            <tbody>{[...s.rules, s.default].map((rule: any) => (
              <tr key={rule.rule_id}><td className="mono">{rule.rule_id}<div className="muted">v{rule.rule_version}{rule.products ? ` · ${rule.products}` : ""}</div></td>
                <td className="mono" style={{ fontSize: 11.5, maxWidth: 420, overflowWrap: "anywhere" }}>{condition(rule.when)}</td><td><Tag value={rule.outcome} /></td></tr>
            ))}</tbody>
          </table></div>
          <h3>Routing</h3>
          {Object.keys(s.transitions).length ? Object.entries<any>(s.transitions).map(([outcome, t]) => (
            <div key={outcome} className="small">{pretty(outcome)} → {t.terminal ? <strong>stop · {pretty(t.final_status)}</strong> : <strong>{t.next ?? "next check"}</strong>}</div>
          )) : <div className="small muted">Every outcome continues to the next check.</div>}
        </div>
        <div>
          <div className="panel">
            <header><h2>Knowledge drift check</h2><Tag value={drift.length ? "REFER" : "PASS"} text={drift.length ? `${drift.length} gaps` : "In step"} /></header>
            <p className="small muted">{r.consistency.length} configured thresholds checked against the knowledge base. It confirms figures are stated, not that every sentence is right.</p>
            {drift.map((f: any) => <div key={f.source + f.fact} className="small">{f.source}: {f.value} not found in {f.documents}</div>)}
          </div>
          <div className="panel">
            <header><h2>Authority</h2></header>
            <dl className="kv small">
              {Object.entries<number>(r.governance.authority.approve).map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt>Approve: {pretty(k)}</dt><dd>level {v}</dd></div>)}
              <dt>Overrides & declines</dt><dd>two people; approver level {r.governance.four_eyes.approver_level}</dd>
              <dt>Evidence window</dt><dd>{r.governance.evidence.due_days} days, reminder day {r.governance.evidence.reminder_days}</dd>
              <dt>AI output retention</dt><dd>{r.governance.retention.ai_raw_output_days} days</dd>
            </dl>
          </div>
          <div className="panel">
            <header><h2>On this machine</h2></header>
            <State loading={system.loading} error={system.error}>
              {system.data && (
                <dl className="kv small">
                  <dt>OCR for scans</dt><dd>{system.data.ocr ? "Available (Windows)" : "Unavailable"}</dd>
                  <dt>Semantic search</dt><dd>{system.data.vector_search ? "Local embeddings on" : "Off (keyword only)"}</dd>
                  <dt>Malware scan</dt><dd>{system.data.malware_scan}</dd>
                  <dt>AI</dt><dd>{system.data.ai.mode === "gemini" ? system.data.ai.model : "Local mode"}</dd>
                </dl>
              )}
            </State>
          </div>
        </div>
      </div>
    </>
  );
}
