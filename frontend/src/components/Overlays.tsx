import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Overlay } from "./ui";

const PAGES: [string, string][] = [["Overview", "/"], ["Applications", "/applications"], ["Review desk", "/reviews"],
  ["Claims", "/claims"], ["Assistant chat", "/assistant"], ["Knowledge library", "/knowledge"], ["Rules", "/network"], ["Audit log", "/audit"]];

/** Ctrl+K: jump to any page, application or claim. */
export function CommandPalette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<[string, string, string][]>([]);
  const [on, setOn] = useState(0);

  useEffect(() => {
    let live = true;
    const pages = PAGES.filter(([n]) => n.toLowerCase().includes(q.toLowerCase())).map(([n, to]) => [n, to, "page"] as [string, string, string]);
    setHits(pages);
    setOn(0);
    if (q.trim().length >= 2) {
      const s = encodeURIComponent(q.trim());
      Promise.all([api(`/applications?search=${s}&page_size=6`), api(`/claims?search=${s}&page_size=4`)]).then(([a, c]) => {
        if (!live) return;
        setHits([...pages,
          ...a.items.map((x: any) => [`${x.application_number} · ${x.applicant_name}`, `/applications/${x.application_number}`, "application"] as [string, string, string]),
          ...c.items.map((x: any) => [`${x.claim_number} · ${x.claimant_name}`, `/claims/${x.claim_number}`, "claim"] as [string, string, string])]);
      }).catch(() => {});
    }
    return () => { live = false; };
  }, [q]);

  const go = (to: string) => { navigate(to); onClose(); };
  return (
    <Overlay onClose={onClose}>
      <div className="palette" role="dialog" aria-label="Quick jump">
        <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Jump to a case, claim or page…" aria-label="Quick jump search"
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setOn((n) => Math.min(n + 1, hits.length - 1)); }
            if (e.key === "ArrowUp") { e.preventDefault(); setOn((n) => Math.max(n - 1, 0)); }
            if (e.key === "Enter" && hits[on]) go(hits[on][1]);
          }} />
        <ul>
          {hits.map(([name, to, kind], i) => <li key={to}><button className={i === on ? "on" : ""} onClick={() => go(to)} onMouseEnter={() => setOn(i)}><span>{name}</span><span className="small mono">{kind}</span></button></li>)}
          {!hits.length && <li className="empty">No matches.</li>}
        </ul>
      </div>
    </Overlay>
  );
}

const DEMOS: [string, string, string, string][] = [
  ["The processing team's assistant", "/assistant", "Look at what needs attention, start a checklist, ask about step 7, flag a risk, send to the underwriter.", "Answers cite the step playbook; nothing is approved by the team or the AI."],
  ["Fast-track pass", "/applications/APP-DEMO-01", "Run the checks. The first one passes the file and the rest are skipped.", "15 checks are skipped, and the rule that stopped it is named."],
  ["Full run", "/applications/APP-DEMO-02", "Run it, then choose any check for its rule, inputs and evidence.", "All 16 checks run; ready for an underwriter."],
  ["Missing evidence", "/applications/APP-DEMO-03", "Run, upload the sample lease (scan or text) under Documents, run again.", "Pending is not adverse; history keeps both runs."],
  ["Contradiction", "/applications/APP-DEMO-04", "Run, open Contradictions, then record a decision as Sam Senior.", "The registration disagrees with the application."],
  ["Claims intelligence", "/claims/CLM-DEMO-05", "Upload the two sample documents, summarise, then ask the assistant.", "No approve or pay button exists."],
  ["Grounded answers", "/knowledge", "Ask about renters limits, then about the weather.", "Current version cited; off-topic refused."],
];

export function Tour({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  return (
    <Overlay onClose={onClose}>
      <aside className="drawer" role="dialog" aria-label="Demo guide">
        <div className="row between"><h2>Demo guide</h2><button className="tiny" onClick={onClose}>Close</button></div>
        <p className="small muted">Seven walkthroughs for a stakeholder demonstration. Start with the first. Sample files are in <code>synthetic_data\documents</code>.</p>
        {DEMOS.map(([title, to, action, look], i) => (
          <div className="demo-step rise" style={{ ["--i" as any]: i }} key={title}>
            <b>{i + 1}</b>
            <div>
              <strong>{title}</strong>
              <div className="small">{action}</div>
              <div className="small muted">Observe: {look}</div>
              <button className="tiny primary" style={{ marginTop: 7 }} onClick={() => { navigate(to); onClose(); }}>Take me there →</button>
            </div>
          </div>
        ))}
      </aside>
    </Overlay>
  );
}
