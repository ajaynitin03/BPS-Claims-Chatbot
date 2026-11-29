import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { Copilot, Documents, ReviewForm, ReviewHistory, SummaryCard, UploadForm } from "../components/shared";
import { ErrorNote, KeyValues, label, PageHead, Pager, pretty, State, Tag, tone, useAppContext, when } from "../components/ui";

export function Claims() {
  const { meta } = useAppContext();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const q = new URLSearchParams({ page: String(page), page_size: "20", ...(search && { search }), ...(status && { status }) });
  const { data, error, loading } = useApi(`/claims?${q}`);
  return (
    <>
      <PageHead eyebrow="Claims intelligence · triage and documentation only" title="Claims">
        <button onClick={() => setCreating(!creating)}>{creating ? "Close" : "+ New claim"}</button>
      </PageHead>
      <div className="notice">Coverage and payment are decided by human adjusters. This tool cannot approve, deny or pay anything.</div>
      {creating && <NewClaim types={meta?.claim_types ?? []} />}
      <div className="panel">
        <div className="row" style={{ marginBottom: 12 }}>
          <input placeholder="Search claim or claimant" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label="Search" />
          <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status">
            <option value="">Any status</option>
            {["NEW", "AWAITING_DOCUMENTS", "NEEDS_REVIEW", "READY_FOR_ADJUSTER", "DOCUMENTS_REQUESTED", "WITH_HUMAN_ADJUSTER"].map((s) => <option key={s} value={s}>{pretty(s)}</option>)}
          </select>
        </div>
        <State loading={loading} error={error} empty={data && !data.items.length}>
          {data && (
            <>
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Claim</th><th>Claimant</th><th>Type</th><th>Loss date</th><th>Status</th><th>Reported</th></tr></thead>
                <tbody>{data.items.map((c: any) => (
                  <tr key={c.claim_number} className="link" onClick={() => navigate(`/claims/${c.claim_number}`)}>
                    <td className="mono"><Link to={`/claims/${c.claim_number}`} onClick={(e) => e.stopPropagation()}>{c.claim_number}</Link></td>
                    <td><strong>{c.claimant_name}</strong></td><td>{pretty(c.claim_type)}</td><td className="mono">{c.loss_date}</td><td><Tag value={c.status} /></td><td className="small muted">{when(c.reported_at)}</td>
                  </tr>
                ))}</tbody>
              </table></div>
              <Pager page={page} pageSize={20} total={data.total} onPage={setPage} />
            </>
          )}
        </State>
      </div>
    </>
  );
}

function NewClaim({ types }: { types: any[] }) {
  const navigate = useNavigate();
  const [f, setF] = useState({ claim_type: "property_water", claimant_name: "", policy_number: "SYN-POL-DEMO-1", loss_date: "", description: "" });
  const [synthetic, setSynthetic] = useState(false);
  const { busy, error, run } = useAction();
  const field = (k: keyof typeof f, text: string, type = "text") => (
    <label className="field">{text}<input type={type} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
  );
  return (
    <form className="panel rise" onSubmit={async (e) => {
      e.preventDefault();
      const { description, ...rest } = f;
      const r = await run("c", () => api("/claims", { method: "POST", json: { ...rest, data: { loss_description: description }, synthetic_attestation: synthetic } }));
      if (r) navigate(`/claims/${(r as any).claim_number}`);
    }}>
      <header><h2>New synthetic claim</h2></header>
      <div className="form-grid">
        <label className="field">Claim type<select value={f.claim_type} onChange={(e) => setF({ ...f, claim_type: e.target.value })}>{types.map((t) => <option key={t.claim_type} value={t.claim_type}>{t.display_name}</option>)}</select></label>
        {field("claimant_name", "Claimant name (fictional)")}
        {field("policy_number", "Policy number")}
        {field("loss_date", "Loss date", "date")}
        {field("description", "Loss description")}
      </div>
      <label className="check"><input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} /> I confirm this is synthetic data.</label>
      <button className="primary" style={{ marginTop: 10 }} disabled={!!busy || !synthetic || !f.claimant_name || !f.loss_date}>Create claim</button>
      <ErrorNote error={error} />
    </form>
  );
}

export function ClaimDetail() {
  const { number } = useParams();
  const { data: c, error, loading, reload } = useApi(`/claims/${number}`);
  const [version, setVersion] = useState(0);
  useEffect(() => setVersion(0), [number]);
  if (!c || c.claim_number !== number) return <State loading={loading} error={error} />;
  const a = c.analysis;
  const lists: [string, string[], string][] = [
    ["Missing information", a.missing_fields.map(label), "evidence"], ["Illegible documents", a.illegible_documents.map(label), "evidence"],
    ["Inconsistencies", a.inconsistencies, "review"], ["Possible duplicates", a.possible_duplicates, "review"], ["Security warnings", a.security_warnings, "decline"],
  ];
  const changed = () => { reload(); setVersion((v) => v + 1); };
  return (
    <>
      <div className="eyebrow"><Link to="/claims">← Claims</Link> · {a.claim_type_name} · <Link to={`/assistant?case=${c.claim_number}`}>Ask the assistant about this case →</Link></div>
      <section className="dossier">
        <div className="dossier-main">
          <h1>{c.claimant_name}</h1>
          <div className="row small" style={{ marginTop: 10 }}><strong className="mono">{c.claim_number}</strong><Tag value={c.status} /><span className="muted">Policy {c.policy_number} · loss {c.loss_date}</span></div>
          <p className="small muted" style={{ marginBottom: 0 }}>{a.disclaimer}</p>
        </div>
        <div className={`verdict ${tone(c.status)}`}>
          <span>Documents received</span>
          <strong>{a.required_documents.filter((d: string) => a.present_documents.includes(d)).length} of {a.required_documents.length}</strong>
        </div>
      </section>
      <ErrorNote error={error} />
      <div className="checks">
        {a.required_documents.map((d: string, i: number) => {
          const have = a.present_documents.includes(d);
          return <div className={`check-card rise ${have ? "pass" : "evidence"}`} style={{ ["--i" as any]: i }} key={d}><b>{have ? "✓ Received" : "… Missing"}</b>{label(d)}</div>;
        })}
      </div>
      {lists.some(([, items]) => items.length) && (
        <div className="checks">{lists.filter(([, items]) => items.length).map(([title, items, cls]) => <div key={title} className={`check-card ${cls}`}><b>{title}</b>{items.map((x) => <div key={x}>{x}</div>)}</div>)}</div>
      )}
      <div className="cols">
        <div className="panel"><header><h2>Claim record</h2><span className="tag plain idle">User supplied</span></header><KeyValues data={{ loss_date: c.loss_date, ...c.data }} /></div>
        <div className="panel"><header><h2>Upload claim document</h2><Tag value={a.suggested_triage_status} text={`Triage: ${pretty(a.suggested_triage_status)}`} /></header>
          <UploadForm key={number} url={`/claims/${number}/documents`} docTypes={a.required_documents} onDone={changed} /></div>
      </div>
      <SummaryCard key={`${number}-${version}`} url={`/claims/${number}/summary`} />
      <Documents documents={c.documents} onChanged={changed} />
      <Copilot key={number} claimNumber={c.claim_number} suggestions={["Summarise the submitted claim documents", "What documents are missing from this claim?", `What is the process for a ${label(c.claim_type)} claim?`]} />
      <div className="panel">
        <header><h2>Human review</h2></header>
        <ReviewForm key={number} url={`/claims/${number}/review`} onDone={reload} actions={[["request_documents", "Request documents"], ["refer_to_adjuster", "Refer to human adjuster"], ["add_note", "Add note"]]} />
        <h3>History</h3>
        <ReviewHistory reviews={c.reviews} />
      </div>
    </>
  );
}
