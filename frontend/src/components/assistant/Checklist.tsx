import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../../api";
import { Icon } from "./Icon";

/** The processing team's checklist: works for any case number, including ones from their own underwriting system. */
type Item = { number: number; name: string; purpose: string; applies: boolean; needs: string | null; outcomes: string; state: string; note: string; system: string | null };
type Sheet = {
  id: number; case_ref: string; product_line: string; status: string; in_this_app: boolean; items: Item[];
  total: number; done: number; open: number[]; next: number | null; fast_track: boolean;
};

const PRODUCTS = ["auto", "homeowners", "renters", "landlord", "life"];
const SYSTEM: Record<string, string> = { PASS: "pass", REFER: "refer", FAIL: "adverse", PENDING_EVIDENCE: "pending", SKIPPED_EARLY_TERMINATION: "skipped", NOT_REACHED: "not reached", NOT_APPLICABLE: "n/a" };
const CHOICES: [string, string, string][] = [["ok", "✓", "Checked, fine"], ["doubt", "?", "I have a doubt"], ["pending", "…", "Waiting for information"], ["risk", "⚑", "Risk"]];

type Props = {
  userKey: string; sheetId: number | null; onSheet: (id: number | null) => void; caseHint: string | null;
  onAsk: (question: string) => void; onClose: () => void; onChanged: () => void;
};

export default function Checklist({ userKey, sheetId, onSheet, caseHint, onAsk, onClose, onChanged }: Props) {
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [recent, setRecent] = useState<{ id: number; case_ref: string; product_line: string; status: string }[]>([]);
  const [ref, setRef] = useState(caseHint ?? "");
  const [product, setProduct] = useState("auto");
  const [open, setOpen] = useState<number | null>(null);
  const [noting, setNoting] = useState<{ step: number; state: string; text: string } | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const attempt = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try { await work(); onChanged(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }, [onChanged]);

  useEffect(() => { if (caseHint) setRef(caseHint); }, [caseHint]);
  useEffect(() => {
    setNoting(null);
    setConfirm(null);
    if (!sheetId) {
      setSheet(null);
      api("/worksheets").then((r) => setRecent(r.items)).catch((e) => setError(e.message));
      return;
    }
    api<Sheet>(`/worksheets/${sheetId}`).then((s) => { setSheet(s); setOpen(s.next); })
      .catch(() => onSheet(null)); // the checklist no longer exists (for example after a demo reset)
  }, [sheetId, userKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = (e: FormEvent) => {
    e.preventDefault();
    attempt(async () => {
      const s = await api<Sheet>("/worksheets", { method: "POST", json: { case_ref: ref, product_line: product } });
      setRef("");
      onSheet(s.id);
    });
  };
  const mark = (step: number, state: string, note = "") => attempt(async () => {
    const s = await api<Sheet>(`/worksheets/${sheet!.id}/steps/${step}`, { method: "PATCH", json: { state, note } });
    setSheet(s);
    setNoting(null);
    if (state === "ok" || state === "fast") setOpen(s.next);
  });
  const choose = (item: Item, state: string) => {
    if (item.state === state) return mark(item.number, "");
    if (state === "ok" || state === "fast") return mark(item.number, state);
    setOpen(item.number);
    setNoting({ step: item.number, state, text: item.state === state ? item.note : "" });
  };
  const flag = () => attempt(async () => {
    setSheet(await api<Sheet>(`/worksheets/${sheet!.id}/flag`, { method: "POST", json: { step: noting!.step, note: noting!.text } }));
    setNoting(null);
  });
  const send = (confirmOpen: boolean) => attempt(async () => {
    if (!confirmOpen && sheet!.open.length) {
      setConfirm(`You have not checked step${sheet!.open.length > 1 ? "s" : ""} ${sheet!.open.join(", ")}.`);
      return;
    }
    setSheet(await api<Sheet>(`/worksheets/${sheet!.id}/send`, { method: "POST", json: { confirm_open: confirmOpen } }));
    setConfirm(null);
  });

  const header = (
    <header>
      <h3>16-step checklist</h3>
      <button type="button" className="icon" onClick={onClose} aria-label="Close checklist"><Icon name="close" /></button>
    </header>
  );

  if (!sheet) {
    return (
      <aside className="sources guide" aria-label="16-step checklist">
        {header}
        <div className="source-list">
          <p className="intro">Start a checklist for the case you are working on. It can be any case number, including one from your underwriting screen.</p>
          <form className="start" onSubmit={start}>
            <label>Case number<input value={ref} onChange={(e) => setRef(e.target.value)} maxLength={48} placeholder="e.g. UW-48213" required /></label>
            <label>Product<select value={product} onChange={(e) => setProduct(e.target.value)}>{PRODUCTS.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>
            <button type="submit" className="solid" disabled={busy || ref.trim().length < 2}>Start checklist</button>
            <small>Made-up case numbers only.</small>
          </form>
          {error && <p className="err" role="alert">{error}</p>}
          {recent.length > 0 && <h4>Recent</h4>}
          {recent.map((r) => (
            <button type="button" key={r.id} className="recent" onClick={() => onSheet(r.id)}>
              <b>{r.case_ref}</b><span>{r.product_line}{r.status === "sent" ? " · sent" : ""}</span>
            </button>
          ))}
        </div>
      </aside>
    );
  }

  return (
    <aside className="sources guide" aria-label="16-step checklist">
      {header}
      <div className="guide-case">
        <div><b>{sheet.case_ref}</b><span>{sheet.product_line}</span></div>
        <button type="button" onClick={() => onSheet(null)}>Change case</button>
        <div className="bar" role="progressbar" aria-label="Steps checked" aria-valuemin={0} aria-valuemax={sheet.total} aria-valuenow={sheet.done}>
          <i style={{ width: `${(sheet.done / sheet.total) * 100}%` }} />
        </div>
        <p>{sheet.fast_track ? "Fast-tracked at step 1. No further steps needed." : sheet.next ? `${sheet.done} of ${sheet.total} checked. Next: step ${sheet.next}.` : `All ${sheet.total} steps checked.`}</p>
      </div>
      <ol className="steps">
        {sheet.items.filter((i) => i.applies).map((item) => {
          const skipped = sheet.fast_track && item.number > 1;
          return (
            <li key={item.number} className={`${item.state ? `is-${item.state}` : ""}${skipped ? " skipped" : ""}${sheet.next === item.number ? " next" : ""}`}>
              <div className="step-line">
                <span className="n">{item.number}</span>
                <button type="button" className="name" aria-expanded={open === item.number} onClick={() => setOpen(open === item.number ? null : item.number)}>{item.name}</button>
                {!skipped && (
                  <span className="marks">
                    {item.number === 1 && <button type="button" title="Passed on the fast track: stop here" aria-label="Step 1 passed on the fast track" aria-pressed={item.state === "fast"} onClick={() => choose(item, "fast")} disabled={busy}>⇥</button>}
                    {CHOICES.map(([state, glyph, title]) => (
                      <button type="button" key={state} title={title} aria-label={`Step ${item.number}: ${title}`} aria-pressed={item.state === state} onClick={() => choose(item, state)} disabled={busy}>{glyph}</button>
                    ))}
                  </span>
                )}
              </div>
              {item.note && noting?.step !== item.number && <p className="note-text">{item.note}</p>}
              {open === item.number && (
                <div className="step-more">
                  <p>{item.purpose}</p>
                  {item.needs && <p><b>Check:</b> {item.needs}</p>}
                  {item.system && <p className="system">This app's own check: <b>{SYSTEM[item.system] ?? item.system}</b></p>}
                  <button type="button" onClick={() => onAsk(`How do I do step ${item.number}, ${item.name}, for ${sheet.product_line}?`)}>Ask the assistant how</button>
                </div>
              )}
              {noting?.step === item.number && (
                <form className="step-note" onSubmit={(e) => { e.preventDefault(); noting.state === "risk" ? flag() : mark(item.number, noting.state, noting.text); }}>
                  <textarea autoFocus value={noting.text} maxLength={500} aria-label={`Note for step ${item.number}`}
                    placeholder={noting.state === "risk" ? "What is the risk?" : noting.state === "doubt" ? "What are you unsure about?" : "What is missing?"}
                    onChange={(e) => setNoting({ ...noting, text: e.target.value })} />
                  <div>
                    <button type="button" onClick={() => setNoting(null)}>Cancel</button>
                    <button type="submit" className="solid" disabled={busy || (noting.state === "risk" && noting.text.trim().length < 3)}>{noting.state === "risk" ? "Flag to underwriter" : "Save"}</button>
                  </div>
                </form>
              )}
            </li>
          );
        })}
      </ol>
      <footer>
        {error && <p className="err" role="alert">{error}</p>}
        {confirm && (
          <div className="warn" role="alertdialog" aria-label="Unchecked steps">
            <p>{confirm}</p>
            <div><button type="button" onClick={() => { setConfirm(null); setOpen(sheet.next); }}>Keep checking</button><button type="button" className="solid" onClick={() => send(true)}>Send anyway</button></div>
          </div>
        )}
        {sheet.status === "sent"
          ? <p className="sent">Sent to the underwriter.</p>
          : !confirm && <button type="button" className="solid wide" disabled={busy} onClick={() => send(false)}>Send to underwriter</button>}
      </footer>
    </aside>
  );
}
