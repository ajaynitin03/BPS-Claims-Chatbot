import { ChangeEvent, useRef, useState } from "react";
import { api, toast, useAction } from "../api";
import { ErrorNote, Tag } from "./ui";

type Report = { ok: boolean; errors: string[]; warnings: string[]; info: any; saved_as?: string };

/** Add or update a KC: paste it or choose a file, check it, then save. Word files become a Markdown draft first. */
export default function KCManager({ onSaved }: { onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [filename, setFilename] = useState("article.kc.yaml");
  const [content, setContent] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const action = useAction();

  async function choose(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setReport(null);
    if (file.name.toLowerCase().endsWith(".docx")) {
      const form = new FormData();
      form.append("file", file);
      const r = await action.run("convert", () => api("/kc/convert", { method: "POST", body: form }));
      if (r) { setContent(r.markdown); setFilename(file.name.replace(/\.docx$/i, ".md")); toast("Word file converted to a Markdown draft. Complete the header, then check it."); }
    } else {
      setContent(await file.text());
      setFilename(file.name);
    }
  }
  async function check() {
    const r = await action.run("check", () => api("/kc/validate", { method: "POST", json: { filename, content } }));
    if (r) setReport(r);
  }
  async function save() {
    const r = await action.run("save", () => api("/kc/import", { method: "POST", json: { filename, content } }));
    if (r) { setReport(r); toast(`Saved ${r.info.kc_id} version ${r.info.version}.`); onSaved(); }
  }

  if (!open) return <section className="panel"><div className="row between"><span className="small muted">Supervisors can add or update articles here.</span><button onClick={() => setOpen(true)}>Add or update an article</button></div></section>;
  return (
    <section className="panel">
      <header><h2>Add or update an article</h2><button className="tiny" onClick={() => setOpen(false)}>Close</button></header>
      <p className="small muted">Paste a structured KC (.kc.yaml) or a Markdown article, or choose a file. A Word file is turned into a Markdown draft for you to finish. Nothing is saved until the check passes and you press Save. The previous version is kept.</p>
      <ErrorNote error={action.error} />
      <div className="row" style={{ marginBottom: 10 }}>
        <input ref={picker} type="file" hidden accept=".md,.yaml,.yml,.docx" onChange={choose} />
        <button onClick={() => picker.current?.click()} disabled={!!action.busy}>Choose a file…</button>
        <label className="small">File name <input value={filename} onChange={(e) => setFilename(e.target.value)} maxLength={120} style={{ width: 240 }} /></label>
      </div>
      <textarea className="kc-editor" rows={12} spellCheck={false} value={content} onChange={(e) => { setContent(e.target.value); setReport(null); }} aria-label="Article text" placeholder="Paste the article here" />
      <div className="row" style={{ marginTop: 10 }}>
        <button className="primary" disabled={!content.trim() || !!action.busy} onClick={check}>{action.busy === "check" ? "Checking…" : "Check"}</button>
        <button disabled={!report?.ok || !!action.busy} onClick={save}>{action.busy === "save" ? "Saving…" : "Save to the Knowledge Center"}</button>
      </div>
      {report && (
        <div className="report" aria-live="polite">
          {report.ok && !report.saved_as && <div className="notice ok"><b>Ready to save.</b> {report.info.kc_id} · version {report.info.version} · {report.info.steps} {report.info.kind === "md" ? "sections" : "steps"}{report.info.replaces ? ` · replaces version ${report.info.current_version}` : " · new article"}.</div>}
          {report.saved_as && <div className="notice ok"><b>Saved</b> as {report.saved_as}. The assistant and the simulator now use it.</div>}
          {report.errors.length > 0 && <div className="notice error"><b>Fix these first</b><ul>{report.errors.map((e) => <li key={e}>{e}</li>)}</ul></div>}
          {report.warnings.length > 0 && <div className="notice warn"><b>Worth checking</b><ul>{report.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
          {report.info.used_by_simulator?.length > 0 && <p className="small muted">Used by the simulator: {report.info.used_by_simulator.join(", ")} <Tag tone="info">answer key checked</Tag></p>}
        </div>
      )}
    </section>
  );
}
