import { DragEvent, FormEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, useAction } from "../api";
import { ErrorNote, label, Tag, useAppContext, when } from "./ui";

export function Copilot({ applicationNumber, claimNumber, suggestions }: { applicationNumber?: string; claimNumber?: string; suggestions: string[] }) {
  const { meta } = useAppContext();
  const [question, setQuestion] = useState("");
  const [product, setProduct] = useState("");
  const [turns, setTurns] = useState<any[]>([]);
  const [asked, setAsked] = useState("");
  const { busy, error, run } = useAction();

  async function ask(q: string) {
    if (q.trim().length < 3) return;
    setAsked(q);
    const answer = await run("ask", () => api("/copilot/ask", {
      method: "POST",
      json: { question: q, product_line: product || null, application_number: applicationNumber ?? null, claim_number: claimNumber ?? null },
    }));
    if (answer) {
      setTurns((t) => [{ q, ...(answer as object) }, ...t]);
      setQuestion("");
    }
  }

  return (
    <div className="panel">
      <header><h2>Ask the guidance</h2><span className="small muted">Answers from retrieved synthetic sources only. It cannot change a case.</span></header>
      <form className="row" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
        <input style={{ flex: 1, minWidth: 220 }} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask a question…" maxLength={500} aria-label="Question" />
        {!applicationNumber && !claimNumber && (
          <select value={product} onChange={(e) => setProduct(e.target.value)} aria-label="Product filter">
            <option value="">All products</option>
            {meta?.products.map((p: any) => <option key={p.product_line} value={p.product_line}>{label(p.product_line)}</option>)}
          </select>
        )}
        <button className="primary" disabled={!!busy || question.trim().length < 3}>Ask</button>
      </form>
      <div className="chips">{suggestions.map((s) => <button key={s} disabled={!!busy} onClick={() => ask(s)}>{s}</button>)}</div>
      <ErrorNote error={error} />
      {busy && <div className="turn"><div className="question">{asked}</div><br /><span className="typing" role="status" aria-label="Searching"><i /><i /><i /></span></div>}
      {turns.map((t, i) => (
        <div className="turn" key={turns.length - i}>
          <div className="question">{t.q}</div>
          <div className="row small" style={{ margin: "4px 0 8px" }}>
            <span className="tag plain ready">{t.provider === "gemini" ? `AI generated · ${t.model}` : "Local extractive mode · no LLM"}</span>
            {t.cached && <span className="tag plain idle">Cached</span>}
            {t.insufficient && <span className="tag plain review">Insufficient evidence</span>}
          </div>
          {t.notice && <div className="notice warn small">{t.notice}</div>}
          <div className="answer">{String(t.answer).replaceAll("**", "")}</div>
          {t.inferences?.length > 0 && (
            <div className="notice warn small" style={{ marginTop: 8 }}><strong>Inferred, not explicit in sources:</strong><ul className="tight">{t.inferences.map((x: string) => <li key={x}>{x}</li>)}</ul></div>
          )}
          {t.sources.some((s: any) => s.cited) && <h3>Cited sources</h3>}
          {t.sources.filter((s: any) => s.cited).map((s: any) => (
            <details className="source" key={s.id}>
              <summary><code>[{s.id}]</code> {s.title} — {s.section} <span className="tag plain idle">{s.kind === "case_evidence" ? "case evidence" : `${s.source_type} · v${s.version}`}</span></summary>
              <pre>{s.text}</pre>
            </details>
          ))}
        </div>
      ))}
    </div>
  );
}

export function UploadForm({ url, docTypes, onDone }: { url: string; docTypes: string[]; onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [docType, setDocType] = useState("");
  const [synthetic, setSynthetic] = useState(false);
  const [result, setResult] = useState<any>(null);
  const { busy, error, run } = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", docType);
    form.append("synthetic_attestation", String(synthetic));
    const r = await run("upload", () => api(url, { method: "POST", body: form }));
    if (r) {
      setResult(r);
      setFile(null);
      if (input.current) input.current.value = "";
      onDone();
    }
  }
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); setFile(e.dataTransfer.files[0] ?? null); };

  return (
    <form onSubmit={submit}>
      <label className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <strong>{file ? file.name : "Drop a document here, or click to choose"}</strong>
        <span className="small muted">Text, Markdown, JSON, PDF, Word, or a scanned PNG/JPG (read with on-device OCR)</span>
        <input type="file" ref={input} accept=".txt,.md,.pdf,.json,.docx,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-label="Document file" />
      </label>
      <label className="check"><input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} /> I confirm this document is synthetic and contains no real personal or company data.</label>
      <div className="row" style={{ marginTop: 10 }}>
        <select value={docType} onChange={(e) => setDocType(e.target.value)} aria-label="Document type">
          <option value="">Detect type automatically</option>
          {docTypes.map((t) => <option key={t} value={t}>{label(t)}</option>)}
        </select>
        <button className="primary" disabled={!!busy || !synthetic || !file}>{busy ? "Reading document…" : "Upload"}</button>
      </div>
      <ErrorNote error={error} />
      {result && (
        <div className={`notice ${result.instruction_like_content ? "warn" : "ok"} small`} style={{ marginTop: 10 }}>
          Added {label(result.doc_type)} with {Object.keys(result.fields).length} extracted field(s){result.method === "ocr" ? " using OCR — please verify the values" : ""}.
          {result.scan_status === "clean" && " Malware scan: clean."}
          {result.instruction_like_content && " Warning: this document contains text resembling instructions to an AI. It is treated as data only."}
        </div>
      )}
    </form>
  );
}

export function Documents({ documents, onChanged }: { documents: any[]; onChanged: () => void }) {
  const [open, setOpen] = useState<Record<string, any>>({});
  const [editing, setEditing] = useState<{ id: number; value: string; comment: string } | null>(null);
  const [aiResult, setAiResult] = useState<any>(null);
  const { busy, error, run } = useAction();

  async function view(ref: string) {
    if (open[ref]) return setOpen((o) => ({ ...o, [ref]: undefined }));
    const d = await run("view", () => api(`/documents/${ref}`));
    if (d) setOpen((o) => ({ ...o, [ref]: d }));
  }
  async function review(id: number, json: object) {
    const ok = await run("review", () => api(`/extractions/${id}/review`, { method: "POST", json }));
    if (ok) { setEditing(null); onChanged(); }
  }
  async function extract(ref: string) {
    const r = await run("ai" + ref, () => api(`/documents/${ref}/ai-extract`, { method: "POST" }));
    if (r) { setAiResult({ ref, ...(r as object) }); onChanged(); }
  }

  if (!documents.length) return <div className="panel empty">No documents submitted.</div>;
  return (
    <>
      <ErrorNote error={error} />
      {documents.map((d) => (
        <div className="panel" key={d.document_ref}>
          <header>
            <h2>{label(d.doc_type)} <span className="muted small mono">{d.filename} · {d.document_ref}</span></h2>
            <div className="row">
              {d.method === "ocr" && <span className="tag plain review">Read by OCR · verify</span>}
              <span className={`tag plain ${d.readability < 0.85 ? "evidence" : "pass"}`}>Readability {Math.round(d.readability * 100)}%</span>
              {d.instruction_like_content && <span className="tag plain decline">Instruction-like text</span>}
              <button className="tiny" onClick={() => view(d.document_ref)}>{open[d.document_ref] ? "Hide" : "View"}</button>
              <a className="button tiny" style={{ fontSize: 12, padding: "2px 9px" }} href={`/api/documents/${d.document_ref}/file`} target="_blank" rel="noreferrer">Original</a>
              <button className="tiny" disabled={!!busy} onClick={() => extract(d.document_ref)}>{busy === "ai" + d.document_ref ? "Checking…" : "AI extraction check"}</button>
            </div>
          </header>
          {open[d.document_ref] && (<>
            {d.content_type.startsWith("image/") && <img className="doc-preview" src={`/api/documents/${d.document_ref}/file`} alt={`Scan of ${label(d.doc_type)}`} />}
            <pre>{open[d.document_ref].text}</pre>
          </>)}
          {aiResult?.ref === d.document_ref && (
            <div className="notice small">
              {aiResult.provider === "gemini" ? "Gemini" : "Local parser (no LLM configured)"}: {aiResult.fields.length} field(s), {aiResult.fields.filter((f: any) => f.agrees).length} agree with the record; {aiResult.fields_added_for_review} new field(s) added for review. {aiResult.notice}
            </div>
          )}
          <div className="table-wrap" tabIndex={0}>
            <table>
              <thead><tr><th>Extracted field</th><th>Value</th><th>Method</th><th>Confidence</th><th>Review</th></tr></thead>
              <tbody>
                {d.extractions.map((e: any) => (
                  <tr key={e.id} style={e.review_status === "rejected" || e.review_status === "corrected" ? { opacity: 0.5 } : undefined}>
                    <td>{label(e.field_name)}</td>
                    <td>
                      {editing?.id === e.id ? (
                        <div className="row">
                          <input value={editing!.value} onChange={(x) => setEditing({ ...editing!, value: x.target.value })} aria-label="Corrected value" />
                          <input placeholder="Reason (required)" value={editing!.comment} onChange={(x) => setEditing({ ...editing!, comment: x.target.value })} aria-label="Reason for correction" />
                          <button className="tiny primary" disabled={editing!.comment.length < 3} onClick={() => review(e.id, { action: "correct", value: editing!.value, reason_code: "R04", comment: editing!.comment })}>Save</button>
                          <button className="tiny" onClick={() => setEditing(null)}>Cancel</button>
                        </div>
                      ) : e.value}
                    </td>
                    <td className="small">{label(e.method)}</td>
                    <td className="mono">{Math.round(e.confidence * 100)}%</td>
                    <td>
                      {e.review_status === "unreviewed" ? (
                        <div className="row" style={{ flexWrap: "nowrap" }}>
                          <button className="tiny" disabled={!!busy} onClick={() => review(e.id, { action: "accept" })}>Accept</button>
                          <button className="tiny" disabled={!!busy} onClick={() => setEditing({ id: e.id, value: e.value ?? "", comment: "" })}>Correct</button>
                          <button className="tiny" disabled={!!busy} onClick={() => review(e.id, { action: "reject", comment: "Rejected by reviewer" })}>Reject</button>
                        </div>
                      ) : <span className="tag plain idle">{e.review_status}{e.reviewed_by ? ` · ${e.reviewed_by}` : ""}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </>
  );
}

const provider = (r: any, local: string) => (r.provider === "gemini" ? `AI generated · ${r.model}` : local);

export function SummaryCard({ url }: { url: string }) {
  const [summary, setSummary] = useState<any>(null);
  const { busy, error, run } = useAction();
  return (
    <div className="panel">
      <header>
        <h2>Case summary</h2>
        <button disabled={!!busy} onClick={async () => { const r = await run("s", () => api(url, { method: "POST" })); if (r) setSummary(r); }}>
          {busy ? "Summarising…" : summary ? "Refresh" : "Generate summary"}
        </button>
      </header>
      <ErrorNote error={error} />
      {summary && (
        <div className="tab-panel">
          <div className="row small"><span className="tag plain ready">{provider(summary, "Rule-based summary · no LLM")}</span>{summary.cached && <span className="tag plain idle">Cached</span>}</div>
          {summary.notice && <div className="notice warn small">{summary.notice}</div>}
          <p><strong>{summary.headline}</strong></p>
          {[["Key facts", summary.key_facts], ["Needs attention", summary.attention_items], ["Suggested next steps", summary.suggested_next_steps]].map(([title, items]: any) => (
            <div key={title}><h3>{title}</h3>{items.length ? <ul className="tight">{items.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul> : <div className="muted">None</div>}</div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Advisory AI helpers: they produce text only and never change an outcome. */
export function AdvisoryCard({ number }: { number: string }) {
  const [look, setLook] = useState<any>(null);
  const [note, setNote] = useState<any>(null);
  const { busy, error, run } = useAction();
  return (
    <div className="panel">
      <header>
        <h2>Assistant drafts</h2>
        <div className="row">
          <button disabled={!!busy} onClick={async () => { const r = await run("look", () => api(`/applications/${number}/second-look`, { method: "POST" })); if (r) setLook(r); }}>{busy === "look" ? "Looking…" : "Second look for inconsistencies"}</button>
          <button disabled={!!busy} onClick={async () => { const r = await run("note", () => api(`/applications/${number}/draft-note`, { method: "POST" })); if (r) setNote(r); }}>{busy === "note" ? "Drafting…" : "Draft review note"}</button>
        </div>
      </header>
      <ErrorNote error={error} />
      {!look && !note && <div className="muted small">Optional help for a reviewer. Rules and people remain authoritative.</div>}
      {look && (
        <div className="tab-panel">
          <h3>Second look <span className="tag plain ready">{provider(look, "Local cross-document check · no LLM")}</span></h3>
          {look.observations.length ? <ul className="tight">{look.observations.map((o: any, i: number) => <li key={i}>{o.observation} <span className="muted small">“{o.evidence_quote}”</span></li>)}</ul> : <div className="muted">Nothing further found beyond the configured checks.</div>}
        </div>
      )}
      {note && (
        <div className="tab-panel">
          <h3>Draft note — edit before use <span className="tag plain ready">{provider(note, "Template · no LLM")}</span></h3>
          <textarea key={note.ai_run_id} defaultValue={`${note.subject}\n\n${note.body}`} style={{ minHeight: 240 }} aria-label="Draft review note" />
        </div>
      )}
    </div>
  );
}

export function ReviewForm({ actions, url, onDone }: { actions: [string, string][]; url: string; onDone: () => void }) {
  const { meta } = useAppContext();
  const [action, setAction] = useState(actions[0][0]);
  const [code, setCode] = useState("R00");
  const [comment, setComment] = useState("");
  const [result, setResult] = useState<any>(null);
  const { busy, error, run } = useAction();
  return (
    <form onSubmit={async (e) => {
      e.preventDefault();
      setResult(null);
      const r = await run("r", () => api(url, { method: "POST", json: { action, reason_code: code, comment } }));
      if (r) { setResult(r); setComment(""); onDone(); }
    }}>
      <div className="row">
        <select value={action} onChange={(e) => setAction(e.target.value)} aria-label="Action">{actions.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
        <select value={code} onChange={(e) => setCode(e.target.value)} aria-label="Reason code">
          {Object.entries(meta?.reason_codes ?? {}).map(([k, v]) => <option key={k} value={k}>{k} — {String(v)}</option>)}
        </select>
      </div>
      <textarea placeholder="Reason for this action (required)" value={comment} onChange={(e) => setComment(e.target.value)} aria-label="Review reason" style={{ margin: "9px 0" }} />
      <button className="primary" disabled={!!busy || comment.trim().length < 3}>{busy ? "Saving…" : "Record action"}</button>
      <ErrorNote error={error} />
      {result && (
        <div className="notice ok small" style={{ marginTop: 10 }}>
          {result.outcome === "pending_second_approval"
            ? <>Proposed. A different person with authority level {result.approver_level} must approve it.</>
            : <>Recorded. Status: <Tag value={result.status} /></>}
          {result.draft_message && (<><div>Reply due {result.due_date}. Draft only, NOT sent ({result.draft_message.adapter}):</div><pre>{`To: ${result.draft_message.to}\nSubject: ${result.draft_message.subject}\n\n${result.draft_message.body}`}</pre></>)}
        </div>
      )}
    </form>
  );
}

export function ReviewHistory({ reviews }: { reviews: any[] }) {
  if (!reviews.length) return <div className="muted">No human actions recorded yet.</div>;
  return (
    <div className="table-wrap" tabIndex={0}>
      <table>
        <thead><tr><th>When</th><th>Reviewer</th><th>Action</th><th>Reason</th></tr></thead>
        <tbody>{reviews.map((r) => (
          <tr key={r.id}><td className="small">{when(r.created_at)}</td><td>{r.reviewer} <span className="muted small">{r.reviewer_role}</span></td><td>{label(r.action)}</td><td>{r.reason_code}: {r.comment}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export function ApprovalCard({ approval, onDone, showCase }: { approval: any; onDone: () => void; showCase?: boolean }) {
  const { user } = useAppContext();
  const [comment, setComment] = useState("");
  const { busy, error, run } = useAction();
  const own = approval.proposed_by === user?.username;
  const decide = async (approve: boolean) => {
    const r = await run(String(approve), () => api(`/approvals/${approval.id}/decide`, { method: "POST", json: { approve, comment } }));
    if (r) onDone();
  };
  return (
    <div className="boxed">
      <h2 style={{ marginBottom: 6 }}>Waiting for a second person</h2>
      <div>{showCase && <><Link to={`/applications/${approval.application_number}`}>{approval.application_number}</Link> · </>}<strong>{pretty2(approval.action)}</strong> proposed by {approval.proposed_by} on {when(approval.proposed_at)}</div>
      <div className="muted small">{approval.reason_code}: {approval.comment}</div>
      {own ? <div className="small" style={{ marginTop: 8 }}>You proposed this, so someone else must decide it.</div> : (
        <div className="row" style={{ marginTop: 8 }}>
          <input style={{ flex: 1, minWidth: 180 }} placeholder="Your reason (required)" value={comment} onChange={(e) => setComment(e.target.value)} aria-label="Second approval reason" />
          <button className="dark tiny" disabled={!!busy || comment.length < 3} onClick={() => decide(true)}>Approve proposal</button>
          <button className="tiny" disabled={!!busy || comment.length < 3} onClick={() => decide(false)}>Reject</button>
        </div>
      )}
      <ErrorNote error={error} />
    </div>
  );
}
const pretty2 = (a: string) => (a === "decline_simulated" ? "Decline (simulated)" : "Approve (simulated)");
