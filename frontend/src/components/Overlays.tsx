import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Overlay } from "./ui";

const PAGES: [string, string][] = [["Simulator", "/simulator"], ["Assistant", "/assistant"],
  ["Knowledge Center", "/knowledge"], ["Team", "/team"], ["Audit log", "/audit"]];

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
