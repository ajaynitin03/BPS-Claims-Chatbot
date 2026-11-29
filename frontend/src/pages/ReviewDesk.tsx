import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { ApprovalCard } from "../components/shared";
import { ErrorNote, label, PageHead, pretty, State, Tabs, Tag, useAppContext, when } from "../components/ui";

type Tab = "queue" | "approvals" | "evidence" | "flags";

export default function ReviewDesk() {
  const { user, refreshCounts } = useAppContext();
  const navigate = useNavigate();
  const queue = useApi("/reviews/queue");
  const approvals = useApi("/approvals");
  const evidence = useApi("/evidence-requests");
  const underwriter = user.role !== "processor";
  const flags = useApi(underwriter ? "/flags" : null);
  const [tab, setTab] = useState<Tab>("queue");
  const close = useAction();
  const reloadAll = () => { queue.reload(); approvals.reload(); evidence.reload(); refreshCounts(); };
  return (
    <>
      <PageHead eyebrow="Human in the loop" title="Review desk" />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "queue", label: `Review queue (${queue.data?.total ?? "…"})` },
        { id: "approvals", label: `Second approvals (${approvals.data?.items.length ?? "…"})` },
        { id: "evidence", label: `Evidence follow-up (${evidence.data?.items.length ?? "…"})` },
        ...(underwriter ? [{ id: "flags" as Tab, label: `From the processing team (${flags.data?.items.length ?? "…"})` }] : []),
      ]} />
      {tab === "queue" && (
        <div className="panel tab-panel">
          <State loading={queue.loading} error={queue.error} empty={queue.data && !queue.data.items.length}>
            {queue.data && (
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Application</th><th>Applicant</th><th>Queue</th><th>Needs level</th><th>Age</th><th>Why it is here</th></tr></thead>
                <tbody>{queue.data.items.map((a: any) => (
                  <tr key={a.application_number} className="link" onClick={() => navigate(`/applications/${a.application_number}`)}>
                    <td className="mono"><Link to={`/applications/${a.application_number}`}>{a.application_number}</Link></td>
                    <td><strong>{a.applicant_name}</strong><div className="small muted">{pretty(a.product_line)} · {a.priority}</div></td>
                    <td><Tag value={a.status} /></td><td className="mono">{a.authority_level ?? "—"}</td><td className="mono">{a.age_days}d</td>
                    <td className="small">{a.reasons.length ? a.reasons.map((r: string) => <div key={r}>{r}</div>) : <span className="muted">File complete — final underwriter review</span>}</td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </State>
        </div>
      )}
      {tab === "approvals" && (
        <div className="tab-panel">
          <p className="small muted">Overrides and declines need a proposer and a different approver with level 3 authority.</p>
          <State loading={approvals.loading} error={approvals.error} empty={approvals.data && !approvals.data.items.length}>
            {approvals.data?.items.map((r: any) => <ApprovalCard key={r.id} approval={r} onDone={reloadAll} showCase />)}
          </State>
        </div>
      )}
      {tab === "flags" && (
        <div className="panel tab-panel">
          <p className="small muted">Risks flagged and checklists handed over from the 16-step checklist.</p>
          <ErrorNote error={close.error} />
          <State loading={flags.loading} error={flags.error} empty={flags.data && !flags.data.items.length}>
            {flags.data && (
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Case</th><th>What</th><th>Details</th><th>From</th><th /></tr></thead>
                <tbody>{flags.data.items.map((f: any) => (
                  <tr key={f.id}>
                    <td className="mono">{f.case_ref}<div className="small muted">{pretty(f.product_line)}</div></td>
                    <td><Tag value={f.kind === "risk" ? "REFER" : "READY_FOR_UNDERWRITER"} text={f.kind === "risk" ? `Risk at step ${f.step}` : "Handed over"} /></td>
                    <td className="small answer">{f.note}</td><td className="small muted">{f.raised_by}<br />{when(f.raised_at)}</td>
                    <td><button className="tiny" disabled={!!close.busy} onClick={async () => { const r = await close.run("f", () => api(`/flags/${f.id}/seen`, { method: "POST" })); if (r) { flags.reload(); refreshCounts(); } }}>Mark seen</button></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </State>
        </div>
      )}
      {tab === "evidence" && (
        <div className="panel tab-panel">
          <p className="small muted">14-day synthetic window with a reminder at day 7. Requests are drafts: nothing is sent by this prototype.</p>
          <ErrorNote error={close.error} />
          <State loading={evidence.loading} error={evidence.error} empty={evidence.data && !evidence.data.items.length}>
            {evidence.data && (
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Application</th><th>State</th><th>Due</th><th>Items</th><th>Requested by</th><th /></tr></thead>
                <tbody>{evidence.data.items.map((e: any) => (
                  <tr key={e.id}>
                    <td className="mono"><Link to={`/applications/${e.application_number}`}>{e.application_number}</Link></td>
                    <td><Tag value={e.state} text={label(e.state)} /></td><td className="mono">{e.due_date}</td>
                    <td className="small">{e.items.map(label).join(", ")}</td><td className="small muted">{e.requested_by}</td>
                    <td><button className="tiny" disabled={!!close.busy} onClick={async () => { const r = await close.run("c", () => api(`/evidence-requests/${e.id}/close`, { method: "POST" })); if (r) reloadAll(); }}>Close</button></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </State>
        </div>
      )}
    </>
  );
}
