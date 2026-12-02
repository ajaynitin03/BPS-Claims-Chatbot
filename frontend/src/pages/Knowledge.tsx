import { FormEvent, useState } from "react";
import { api, useAction, useApi } from "../api";
import KCDiff from "../components/KCDiff";
import KCManager from "../components/KCManager";
import { PageHead, State, Tag, useAppContext } from "../components/ui";

/** The Knowledge Center articles the Academy and the simulator are built on. */
export default function Knowledge() {
  const { user } = useAppContext();
  const { data: docs, error, loading, reload } = useApi("/knowledge");
  const [open, setOpen] = useState<any>(null);
  const action = useAction();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[] | null>(null);
  const [searched, setSearched] = useState("");

  async function search(e: FormEvent) {
    e.preventDefault();
    const term = q.trim();
    if (term.length < 2) return;
    const r = await action.run("s", () => api(`/knowledge/search?q=${encodeURIComponent(term)}`));
    if (r) { setHits(r); setSearched(term); }
  }
  async function openArticle(doc_id: string, version: string) {
    const r = await action.run("d", () => api(`/knowledge/${doc_id}?version=${version}`));
    if (r) setOpen(r);
  }
  return (
    <>
      <PageHead title="Knowledge Center" subtitle="The only source the Academy and the simulator teach from." />
      <section className="panel">
        <form className="kc-search" onSubmit={search} role="search">
          <label className="sr-only" htmlFor="kc-q">Search the Knowledge Center</label>
          <input id="kc-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search the KC, for example: member number does not match" />
          <button className="primary" disabled={q.trim().length < 2 || action.busy === "s"}>Search</button>
          {hits && <button type="button" onClick={() => { setHits(null); setQ(""); }}>Clear</button>}
        </form>
        {hits && (
          <div className="hits" aria-live="polite">
            <p className="small muted">{hits.length ? `${hits.length} matching step${hits.length === 1 ? "" : "s"} for “${searched}”` : `Nothing in the approved KCs matches “${searched}”.`}</p>
            {hits.map((h) => (
              <article key={h.chunk_id} className="hit">
                <div className="row between"><b>{h.heading}</b><span className="mono small muted">{h.doc_id}</span></div>
                <p className="answer small">{h.text.replace(/^KC-[\w-]+ /, "")}</p>
                <button className="linklike small" onClick={() => openArticle(h.doc_id, h.version)}>Open the full article</button>
              </article>
            ))}
          </div>
        )}
      </section>
      {(user.role === "supervisor" || user.role === "admin") && <KCManager onSaved={() => { reload(); setOpen(null); }} />}
      {open && (
        <section className="panel" ref={(el) => el?.scrollIntoView({ block: "nearest" })}>
          <header>
            <h2>{open.title}</h2>
            <div className="row"><Tag tone={open.status === "approved" ? "ok" : "warn"}>{open.status === "approved" ? "Approved" : "Placeholder"}</Tag><span className="muted small">Version {open.version}</span><button className="tiny" onClick={() => setOpen(null)}>Close</button></div>
          </header>
          {open.status !== "approved" && <div className="notice warn">This article is a placeholder. It is not used for answers or scenarios until the client supplies the real KC.</div>}
          <KCDiff kcId={open.doc_id} />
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
                <tr key={d.doc_id + d.version} className="clickable" onClick={() => openArticle(d.doc_id, d.version)}>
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
