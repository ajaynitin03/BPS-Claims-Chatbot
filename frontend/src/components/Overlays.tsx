import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Overlay } from "./ui";

const PAGES: [string, string][] = [["Simulator", "/simulator"], ["Assistant chat", "/assistant"],
  ["Knowledge Center", "/knowledge"], ["Audit log", "/audit"]];

/** Ctrl+K: jump to a page or search the Knowledge Center. */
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
      api(`/kc/search?q=${encodeURIComponent(q.trim())}`).then((found: any) => {
        if (!live) return;
        setHits([...pages, ...(found.results ?? []).slice(0, 6).map((x: any) => [`${x.kc_id} · ${x.title}`, "/knowledge", "KC"] as [string, string, string])]);
      }).catch(() => {});
    }
    return () => { live = false; };
  }, [q]);

  const go = (to: string) => { navigate(to); onClose(); };
  return (
    <Overlay onClose={onClose}>
      <div className="palette" role="dialog" aria-label="Quick jump">
        <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Jump to a page or find a KC…" aria-label="Quick jump search"
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setOn((n) => Math.min(n + 1, hits.length - 1)); }
            if (e.key === "ArrowUp") { e.preventDefault(); setOn((n) => Math.max(n - 1, 0)); }
            if (e.key === "Enter" && hits[on]) go(hits[on][1]);
          }} />
        <ul>
          {hits.map(([name, to, kind], i) => <li key={`${to}-${name}`}><button className={i === on ? "on" : ""} onClick={() => go(to)} onMouseEnter={() => setOn(i)}><span>{name}</span><span className="small mono">{kind}</span></button></li>)}
          {!hits.length && <li className="empty">No matches.</li>}
        </ul>
      </div>
    </Overlay>
  );
}

const DEMOS: [string, string, string, string][] = [
  ["Practise a clean renewal", "/simulator", "Start the clean renewal in guided mode. Callouts on the EWL screens point to the next action.", "Each action is checked against the KC step it belongs to."],
  ["Member Number mismatch", "/simulator", "Start the mismatch scenario in practice mode and rescan the document when the numbers differ.", "Skipping the rescan fails the attempt, because that step is critical."],
  ["System error during renewal", "/simulator", "Start it in test mode: no hints, no feedback until the score at the end.", "Raising the IT ticket and pending the item are scored."],
  ["Ask the assistant", "/assistant", "Ask what to do in step 14, then ask what is next.", "Answers cite the KC step; anything outside the KC is answered with \"not covered\"."],
  ["The Knowledge Center", "/knowledge", "Open the VPP NAR article and read it step by step.", "The three other articles are placeholders and are never used in answers."],
];

export function Tour({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  return (
    <Overlay onClose={onClose}>
      <aside className="drawer" role="dialog" aria-label="Demo guide">
        <div className="row between"><h2>Demo guide</h2><button className="tiny" onClick={onClose}>Close</button></div>
        <p className="small muted">Five walkthroughs for a demonstration. Start with the first.</p>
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
