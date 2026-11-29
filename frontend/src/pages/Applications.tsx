import { FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Link } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { ErrorNote, label, PageHead, Pager, pretty, State, Tag, useAppContext, when } from "../components/ui";

const STATUSES = ["NEW", "SIMULATED_FAST_TRACK_PASS", "READY_FOR_UNDERWRITER", "AWAITING_EVIDENCE", "HUMAN_REVIEW", "HUMAN_DECLINE_REVIEW",
  "PENDING_SECOND_APPROVAL", "INFORMATION_REQUESTED", "NEEDS_REEVALUATION", "HUMAN_APPROVED_SIMULATED", "HUMAN_DECLINED_SIMULATED"];
const OUTCOMES = ["PASS", "FAIL", "REFER", "PENDING_EVIDENCE", "NOT_APPLICABLE", "SKIPPED_EARLY_TERMINATION", "NOT_REACHED"];

export default function Applications() {
  const { meta } = useAppContext();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const page = Number(params.get("page") ?? 1);
  const query = new URLSearchParams(params);
  query.set("page_size", "20");
  const { data, error, loading } = useApi(`/applications?${query}`);
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    v ? next.set(k, v) : next.delete(k);
    if (k !== "page") next.delete("page");
    setParams(next);
  };
  const select = (k: string, placeholder: string, options: [string, string][]) => (
    <select value={params.get(k) ?? ""} onChange={(e) => set(k, e.target.value)} aria-label={placeholder}>
      <option value="">{placeholder}</option>
      {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
    </select>
  );

  return (
    <>
      <PageHead eyebrow="Underwriting" title="Applications">
        <button className="primary" onClick={() => setCreating(!creating)}>{creating ? "Close" : "+ New application"}</button>
      </PageHead>
      {creating && <NewApplication />}
      <div className="panel">
        <div className="row" style={{ marginBottom: 12 }}>
          <input placeholder="Search number or applicant" value={params.get("search") ?? ""} onChange={(e) => set("search", e.target.value)} aria-label="Search" />
          {select("product_line", "All products", (meta?.products ?? []).map((p: any) => [p.product_line, label(p.product_line)]))}
          {select("status", "Any status", STATUSES.map((s) => [s, pretty(s)]))}
          {select("priority", "Any priority", [["high", "High"], ["normal", "Normal"], ["low", "Low"]])}
          {select("scenario", "Scenario…", (meta?.scenarios ?? []).map((s: any) => [s.scenario_id, `${s.scenario_id} ${s.name}`]))}
          {select("outcome", "…with outcome", OUTCOMES.map((s) => [s, pretty(s)]))}
          <label className="small muted">From <input type="date" value={params.get("received_from") ?? ""} onChange={(e) => set("received_from", e.target.value)} /></label>
          <label className="small muted">To <input type="date" value={params.get("received_to") ?? ""} onChange={(e) => set("received_to", e.target.value)} /></label>
          <button className="tiny ghost" onClick={() => setParams({})}>Clear filters</button>
        </div>
        <State loading={loading} error={error} empty={data && !data.items.length}>
          {data && (
            <>
              <div className="table-wrap" tabIndex={0}>
                <table>
                  <thead><tr><th>Application</th><th>Applicant</th><th>Product</th><th>Status</th><th>Priority</th><th>Channel</th><th>Age</th><th>Received</th></tr></thead>
                  <tbody>{data.items.map((a: any) => (
                    <tr key={a.application_number} className="link" onClick={() => navigate(`/applications/${a.application_number}`)}>
                      <td className="mono"><Link to={`/applications/${a.application_number}`} onClick={(e) => e.stopPropagation()}>{a.application_number}</Link></td>
                      <td><strong>{a.applicant_name}</strong></td><td>{pretty(a.product_line)}</td><td><Tag value={a.status} /></td>
                      <td>{a.priority === "high" ? <span className="tag plain review">High</span> : <span className="muted">{a.priority}</span>}</td>
                      <td className="muted">{label(a.channel)}</td><td className="mono">{a.age_days}d</td><td className="small muted">{when(a.received_at)}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <Pager page={page} pageSize={20} total={data.total} onPage={(p) => set("page", String(p))} />
            </>
          )}
        </State>
      </div>
    </>
  );
}

function NewApplication() {
  const { meta } = useAppContext();
  const navigate = useNavigate();
  const [product, setProduct] = useState("renters");
  const [values, setValues] = useState<Record<string, string>>({ "territory.state": "TX" });
  const [synthetic, setSynthetic] = useState(false);
  const { busy, error, run } = useAction();
  const cfg = meta?.products.find((p: any) => p.product_line === product);
  const input = (key: string, text: string, type = "text", options?: string[]) => (
    <label className="field" key={key}>{text}
      {type === "select" || type === "boolean" ? (
        <select value={values[key] ?? ""} onChange={(e) => setValues({ ...values, [key]: e.target.value })}>
          <option value="">—</option>
          {(type === "boolean" ? ["true", "false"] : options!).map((o) => <option key={o} value={o}>{o === "true" ? "Yes" : o === "false" ? "No" : label(o)}</option>)}
        </select>
      ) : <input type={type} value={values[key] ?? ""} onChange={(e) => setValues({ ...values, [key]: e.target.value })} />}
    </label>
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    const data: Record<string, any> = { declarations: { e_signature: true, synthetic_attestation: true } };
    const applicant: Record<string, string> = {};
    const types: Record<string, string> = Object.fromEntries(cfg.form_fields.map((f: any) => [f.path, f.type]));
    for (const [key, raw] of Object.entries(values)) {
      if (raw === "") continue;
      const [section, field] = key.split(".");
      if (section === "applicant") applicant[field] = raw;
      else {
        if (!key.startsWith("territory.") && !(key in types)) continue;
        data[section] ??= {};
        data[section][field] = types[key] === "number" ? Number(raw) : types[key] === "boolean" ? raw === "true" : raw;
      }
    }
    const r = await run("create", () => api("/applications", { method: "POST", json: { product_line: product, applicant, data, synthetic_attestation: synthetic } }));
    if (r) navigate(`/applications/${(r as any).application_number}`);
  }

  return (
    <form className="panel rise" onSubmit={submit}>
      <header>
        <h2>New synthetic application</h2>
        <select value={product} onChange={(e) => setProduct(e.target.value)} aria-label="Product">
          {meta?.products.map((p: any) => <option key={p.product_line} value={p.product_line}>{p.display_name}</option>)}
        </select>
      </header>
      <p className="muted small">Use invented details only. Leave fields blank to see how missing information is handled.</p>
      <div className="form-grid">
        {input("applicant.first_name", "First name *")}
        {input("applicant.last_name", "Last name *")}
        {input("applicant.date_of_birth", "Date of birth", "date")}
        {input("applicant.email", "Email (@example.com)", "email")}
        {input("applicant.address_line", "Address")}
        {input("territory.state", "State")}
        {input("territory.postal_code", "Postal code")}
        {cfg?.form_fields.map((f: any) => input(f.path, f.label, f.type, f.options))}
      </div>
      <label className="check"><input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} /> I confirm this is synthetic data.</label>
      <div style={{ marginTop: 10 }}><button className="primary" disabled={!!busy || !synthetic || !values["applicant.first_name"] || !values["applicant.last_name"]}>{busy ? "Creating…" : "Create application"}</button></div>
      <ErrorNote error={error} />
    </form>
  );
}
