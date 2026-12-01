import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";

/** The right-hand pane: a Confluence-style KC search and page. Reading and searching are logged but never marked wrong. */
export default function Confluence({ onLog }: { onLog: (action: string, value?: any) => void }) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<any[] | null>(null);
  const [page, setPage] = useState<any>(null);
  const [tab, setTab] = useState<"notes" | "screens">("notes");
  const [error, setError] = useState<string | null>(null);

  async function search(e?: FormEvent) {
    e?.preventDefault();
    setError(null);
    try {
      const r = await api(`/kc/search?q=${encodeURIComponent(q)}`);
      setResults(r.results);
      setPage(null);
      onLog("kc.search", { q });
    } catch (err) { setError((err as Error).message); }
  }
  async function open(id: string) {
    setError(null);
    try {
      setPage(await api(`/kc/${id}`));
      setTab("notes");
      onLog("kc.open", { kc_id: id });
    } catch (err) { setError((err as Error).message); }
  }
  useEffect(() => { void search(); /* first load lists every article */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="cf" aria-label="Confluence">
      <div className="cf-bar"><b>Confluence</b><span>Knowledge Center</span></div>
      <form className="cf-search" onSubmit={search} role="search">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search the KC articles" aria-label="Search the KC articles" />
        <button className="primary" type="submit">Search</button>
      </form>
      {error && <div className="notice error small">{error}</div>}
      {!page && results && (
        <ul className="cf-results">
          {results.length === 0 && <li className="muted small">No articles found. Try other words.</li>}
          {results.map((r) => (
            <li key={r.kc_id}>
              <button className="cf-hit" onClick={() => open(r.kc_id)}>
                <b>{r.title}</b>
                <span className="mono small muted">{r.kc_id} · v{r.version}</span>
                <span className="small">{r.snippet || r.summary}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {page && (
        <div className="cf-page">
          <button className="tiny ghost" onClick={() => setPage(null)}>← Back to results</button>
          <h2>{page.title}</h2>
          <div className="small muted mono">{page.kc_id} · v{page.version} · effective {page.effective_date}</div>
          {page.summary && <p className="small">{page.summary}</p>}
          <div className="cf-tabs" role="tablist">
            <button role="tab" aria-selected={tab === "notes"} className={tab === "notes" ? "on" : ""} onClick={() => setTab("notes")}>KC notes</button>
            {page.screens.length > 0 && <button role="tab" aria-selected={tab === "screens"} className={tab === "screens" ? "on" : ""} onClick={() => setTab("screens")}>Screens &amp; process flow</button>}
          </div>
          {tab === "notes" && (
            <table className="cf-table">
              <thead><tr><th>Step No.</th><th>Process Step / Decision Guidance</th><th>THEN…</th></tr></thead>
              <tbody>
                {page.steps.map((s: any) => (
                  <Rows key={s.step} s={s} />
                ))}
              </tbody>
            </table>
          )}
          {tab === "screens" && (
            <ul className="cf-screens">
              {page.screens.map((s: any) => (
                <li key={s.id}><b>Screen {s.id}</b> · {s.name}{s.callouts.map((c: string, i: number) => <div className="cf-callout" key={i}>{c}</div>)}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function Rows({ s }: { s: any }) {
  const branches: any[] = s.branches ?? [];
  return (
    <>
      {s.text && <tr><td>{s.step}</td><td>{s.text}</td><td /></tr>}
      {branches.map((b, i) => (
        <tr key={i} className="branch">
          <td>{!s.text && i === 0 ? s.step : ""}</td>
          <td><b>IF…</b> {b.if}</td>
          <td>
            {b.then.length > 0 && <><b>THEN…</b>{b.then.map((t: string, j: number) => <div key={j}>{t}</div>)}</>}
            {b.continue_to && <div>Continue to Step {b.continue_to}</div>}
          </td>
        </tr>
      ))}
    </>
  );
}
