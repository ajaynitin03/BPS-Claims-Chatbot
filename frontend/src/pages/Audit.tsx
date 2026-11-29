import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { ErrorNote, formatValue, label, PageHead, Pager, State, when } from "../components/ui";

export default function Audit() {
  const [params, setParams] = useSearchParams();
  const ref = params.get("entity_ref") ?? "";
  const [page, setPage] = useState(1);
  const [includeSeed, setIncludeSeed] = useState(false);
  const q = new URLSearchParams({ page: String(page), include_seed: String(includeSeed), ...(ref && { entity_ref: ref }) });
  const { data, error, loading, reload } = useApi(`/audit?${q}`);
  const [ai, setAi] = useState<any>(null);
  const [chain, setChain] = useState<any>(null);
  const action = useAction();
  return (
    <>
      <PageHead eyebrow="Hash-chained, tamper-evident" title="Audit log">
        <button className="primary" disabled={!!action.busy} onClick={async () => { const r = await action.run("v", () => api("/audit/verify")); if (r) setChain(r); }}>Verify chain</button>
        <button onClick={reload}>Refresh</button>
      </PageHead>
      <ErrorNote error={action.error} />
      {chain && <div className={`notice ${chain.intact ? "ok" : "error"}`}>{chain.intact
        ? `Chain intact across ${chain.entries} entries. Head ${chain.head?.slice(0, 16)}…`
        : `Chain broken at entry #${chain.first_broken_id}. Someone changed or removed a record.`}</div>}
      {ai && (
        <div className="panel rise">
          <header><h2>AI run #{ai.id}</h2><button className="tiny" onClick={() => setAi(null)}>Close</button></header>
          <dl className="kv small">{Object.entries(ai).filter(([k]) => k !== "output").map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt>{label(k)}</dt><dd>{formatValue(v)}</dd></div>)}</dl>
          <pre>{JSON.stringify(ai.output, null, 2)}</pre>
        </div>
      )}
      <div className="panel">
        <div className="row" style={{ marginBottom: 12 }}>
          <input placeholder="Filter by case reference" value={ref} onChange={(e) => { setPage(1); setParams(e.target.value ? { entity_ref: e.target.value } : {}); }} aria-label="Case reference" />
          <label className="check"><input type="checkbox" checked={includeSeed} onChange={(e) => { setIncludeSeed(e.target.checked); setPage(1); }} /> include seeded history</label>
        </div>
        <State loading={loading} error={error} empty={data && !data.items.length}>
          {data && (
            <>
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Case</th><th>Previous → new</th><th>Reason / references</th></tr></thead>
                <tbody>{data.items.map((a: any) => (
                  <tr key={a.id}>
                    <td className="small muted">{when(a.created_at)}</td><td className="small">{a.actor}<br /><span className="muted">{a.role}</span></td><td><strong className="small">{label(a.action)}</strong><div className="mono muted" style={{ fontSize: 10.5 }}>{a.entry_hash.slice(0, 10)}</div></td><td className="mono small">{a.entity_ref}</td>
                    <td className="small" style={{ maxWidth: 340, overflowWrap: "anywhere" }}>{a.previous_state && <div className="muted">{formatValue(a.previous_state)}</div>}{a.new_state && <div>→ {formatValue(a.new_state)}</div>}</td>
                    <td className="small">
                      {a.reason}
                      {a.rule_config_hash && <div className="muted mono">rules {a.rule_config_hash.slice(0, 12)}</div>}
                      {a.ai_run_id && <button className="tiny" onClick={async () => { const r = await action.run("ai", () => api(`/ai-runs/${a.ai_run_id}`)); if (r) setAi(r); }}>AI run #{a.ai_run_id}</button>}
                    </td>
                  </tr>
                ))}</tbody>
              </table></div>
              <Pager page={page} pageSize={30} total={data.total} onPage={setPage} />
            </>
          )}
        </State>
      </div>
    </>
  );
}
