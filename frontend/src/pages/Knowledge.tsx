import { useState } from "react";
import { api, useAction, useApi } from "../api";
import { PageHead, State, Tag } from "../components/ui";

/** The Knowledge Center articles the simulator and the assistant are built on. */
export default function Knowledge() {
  const { data: docs, error, loading } = useApi("/knowledge");
  const [open, setOpen] = useState<any>(null);
  const action = useAction();
  return (
    <>
      <PageHead title="Knowledge Center" subtitle="The only source the simulator and the assistant use." />
      {open && (
        <section className="panel" ref={(el) => el?.scrollIntoView({ block: "nearest" })}>
          <header>
            <h2>{open.title}</h2>
            <div className="row"><Tag tone={open.status === "approved" ? "ok" : "warn"}>{open.status === "approved" ? "Approved" : "Placeholder"}</Tag><span className="muted small">Version {open.version}</span><button className="tiny" onClick={() => setOpen(null)}>Close</button></div>
          </header>
          {open.status !== "approved" && <div className="notice warn">This article is a placeholder. It is not used for answers or scenarios until the client supplies the real KC.</div>}
          {open.sections.map((s: any) => (
            <div className="passage" key={s.chunk_id}>
              <h3>{s.heading}</h3>
              <div className="answer">{s.text}</div>
            </div>
          ))}
        </section>
      )}
      <section className="panel flush">
        <State loading={loading} error={error ?? action.error} empty={docs && !docs.length} emptyText="No articles have been loaded.">
          {docs && (
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Article</th><th>KC ID</th><th>Version</th><th>Status</th><th>Passages</th><th>Effective</th></tr></thead>
              <tbody>{docs.map((d: any) => (
                <tr key={d.doc_id + d.version} className="clickable" onClick={async () => { const r = await action.run("d", () => api(`/knowledge/${d.doc_id}?version=${d.version}`)); if (r) setOpen(r); }}>
                  <td><button className="linklike">{d.title}</button></td>
                  <td className="mono">{d.doc_id}</td>
                  <td className="mono">{d.version}</td>
                  <td><Tag tone={d.status === "approved" ? "ok" : "warn"}>{d.status === "approved" ? "Approved" : "Placeholder"}</Tag></td>
                  <td className="mono">{d.chunks}</td><td className="mono">{d.effective_date}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </State>
      </section>
    </>
  );
}
