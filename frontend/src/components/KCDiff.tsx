import { useEffect, useState } from "react";
import { api, useAction } from "../api";
import { ErrorNote } from "./ui";

/** Compare two versions of a KC, step by step. Shown only when an article has more than one version. */
export default function KCDiff({ kcId }: { kcId: string }) {
  const [versions, setVersions] = useState<string[]>([]);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [diff, setDiff] = useState<any>(null);
  const action = useAction();

  useEffect(() => {
    setDiff(null);
    api(`/kc/${kcId}/versions`).then((r) => {
      setVersions(r.versions);
      setA(r.versions[r.versions.length - 2] ?? "");
      setB(r.versions[r.versions.length - 1] ?? "");
    }).catch(() => setVersions([]));
  }, [kcId]);
  if (versions.length < 2) return null;

  async function compare() {
    const r = await action.run("diff", () => api(`/kc/${kcId}/diff?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`));
    if (r) setDiff(r);
  }
  return (
    <div className="diff">
      <h3>What changed between versions</h3>
      <div className="row">
        <label className="small">From <select value={a} onChange={(e) => setA(e.target.value)}>{versions.map((v) => <option key={v}>{v}</option>)}</select></label>
        <label className="small">to <select value={b} onChange={(e) => setB(e.target.value)}>{versions.map((v) => <option key={v}>{v}</option>)}</select></label>
        <button disabled={a === b || !!action.busy} onClick={compare}>Compare</button>
      </div>
      <ErrorNote error={action.error} />
      {diff && (
        <div className="diff-list" aria-live="polite">
          {diff.steps.length === 0 && diff.details.length === 0 && <p className="small muted">No differences.</p>}
          {diff.details.map((d: any) => <p key={d.field} className="small"><b>{d.field.replaceAll("_", " ")}</b> changed: <del>{d.before}</del> → <ins>{d.after}</ins></p>)}
          {diff.steps.map((c: any) => (
            <div key={c.step} className={`change ${c.change}`}>
              <b>Step {c.step} {c.change}</b>
              {c.before && <div className="small"><del>{c.before}</del></div>}
              {c.after && <div className="small"><ins>{c.after}</ins></div>}
            </div>
          ))}
          <p className="small muted">{diff.unchanged} step{diff.unchanged === 1 ? "" : "s"} unchanged.</p>
        </div>
      )}
    </div>
  );
}
