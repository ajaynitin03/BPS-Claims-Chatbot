import { useState } from "react";
import { api, useAction, useApi } from "../api";
import { Copilot } from "../components/shared";
import { label, PageHead, State } from "../components/ui";

export default function Knowledge() {
  const { data: docs, error, loading } = useApi("/knowledge");
  const [open, setOpen] = useState<any>(null);
  const action = useAction();
  return (
    <>
      <PageHead eyebrow="Single questions with sources, and the library behind them" title="Knowledge" />
      <Copilot suggestions={[
        "What does the synthetic renters insurance guide say about personal property limits?",
        "What documents are needed for a water damage claim?",
        "How does the fast-track gate work?",
        "What is the difference between actual cash value and replacement cost?",
        "What is the weather in Paris?"]} />
      {open && (
        <div className="panel rise" ref={(el) => el?.scrollIntoView({ behavior: "smooth", block: "nearest" })}>
          <header><h2>{open.title} <span className="tag plain idle">v{open.version} · {open.status}</span></h2><button className="tiny" onClick={() => setOpen(null)}>Close</button></header>
          <div className="notice warn small">Synthetic demonstration content — not actual policy or underwriting rules.</div>
          {open.sections.map((s: any) => <div key={s.chunk_id}><h3>{s.heading} <span className="mono">{s.chunk_id}</span></h3><div className="answer small">{s.text}</div></div>)}
        </div>
      )}
      <div className="panel">
        <header><h2>Library</h2><span className="small muted">Only approved, current versions are used for answers</span></header>
        <State loading={loading} error={error ?? action.error}>
          {docs && (
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Document</th><th>Product</th><th>Type</th><th>Source</th><th>Version</th><th>Status</th><th>Effective</th></tr></thead>
              <tbody>{docs.map((d: any) => (
                <tr key={d.doc_id + d.version} className="link" onClick={async () => { const r = await action.run("d", () => api(`/knowledge/${d.doc_id}?version=${d.version}`)); if (r) setOpen(r); }}>
                  <td><button className="tiny ghost" style={{ textAlign: "left" }}>{d.title}</button> <span className="muted small mono">{d.doc_id}</span></td>
                  <td>{d.product_line}</td><td>{label(d.doc_type)}</td><td>{d.source_type}</td><td className="mono">{d.version}</td>
                  <td><span className={`tag plain ${d.status === "approved" ? "pass" : "review"}`}>{d.status}</span></td><td className="mono">{d.effective_date}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </State>
      </div>
    </>
  );
}
