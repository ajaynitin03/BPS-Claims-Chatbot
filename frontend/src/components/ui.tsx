import { createContext, ReactNode, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";

export const AppContext = createContext<{ meta: any; user: any; refreshCounts: () => void }>({ meta: null, user: null, refreshCounts: () => {} });
export const useAppContext = () => useContext(AppContext);

/** tone + glyph: meaning is never carried by colour alone */
const KIND: Record<string, [string, string]> = {
  PASS: ["pass", "✓"], SIMULATED_FAST_TRACK_PASS: ["pass", "✓"], HUMAN_APPROVED_SIMULATED: ["pass", "✓"], READY_FOR_ADJUSTER: ["pass", "✓"],
  READY_FOR_UNDERWRITER: ["ready", "→"], NEW: ["ready", "•"], WITH_HUMAN_ADJUSTER: ["ready", "→"],
  FAIL: ["decline", "✕"], HUMAN_DECLINE_REVIEW: ["decline", "✕"], HUMAN_DECLINED_SIMULATED: ["decline", "✕"], ERROR: ["decline", "!"], overdue: ["decline", "!"],
  REFER: ["review", "!"], HUMAN_REVIEW: ["review", "!"], NEEDS_REVIEW: ["review", "!"], NEEDS_REEVALUATION: ["review", "↻"],
  PENDING_SECOND_APPROVAL: ["review", "2"], reminder_due: ["review", "!"],
  PENDING_EVIDENCE: ["evidence", "…"], AWAITING_EVIDENCE: ["evidence", "…"], AWAITING_DOCUMENTS: ["evidence", "…"],
  INFORMATION_REQUESTED: ["evidence", "✉"], DOCUMENTS_REQUESTED: ["evidence", "✉"],
  NOT_APPLICABLE: ["idle", "–"], SKIPPED_EARLY_TERMINATION: ["idle", "»"], NOT_REACHED: ["idle", "»"], on_track: ["pass", "✓"],
};
const SHORT: Record<string, string> = {
  SIMULATED_FAST_TRACK_PASS: "Fast-track pass", SKIPPED_EARLY_TERMINATION: "Skipped · early stop", PENDING_EVIDENCE: "Pending evidence",
  HUMAN_APPROVED_SIMULATED: "Approved (simulated)", HUMAN_DECLINED_SIMULATED: "Declined (simulated)", PENDING_SECOND_APPROVAL: "Needs 2nd approval",
};
export const tone = (v: string) => KIND[v]?.[0] ?? "idle";
export const glyph = (v: string) => KIND[v]?.[1] ?? "•";
export const label = (v?: string | null) => (v ?? "").replaceAll("_", " ");
export const pretty = (v?: string | null) => (v ? (SHORT[v] ?? v.replaceAll("_", " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase())) : "");
export const when = (v?: string | null) => (v ? new Date(v).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");

export const Tag = ({ value, text, plain }: { value: string; text?: string; plain?: boolean }) => (
  <span className={`tag ${tone(value)} ${plain ? "plain" : ""}`}>{!plain && <b aria-hidden>{glyph(value)}</b>}{text ?? pretty(value)}</span>
);

export function State({ loading, error, empty, children }: { loading?: boolean; error?: string | null; empty?: boolean | null; children?: ReactNode }) {
  if (error) return <div className="notice error" role="alert">{error}</div>;
  if (loading && !children) return <div aria-busy="true" aria-label="Loading"><div className="skeleton" style={{ width: "62%" }} /><div className="skeleton" /><div className="skeleton" style={{ width: "81%" }} /></div>;
  if (empty) return <div className="empty">Nothing here yet.</div>;
  return <>{children}</>;
}

export const ErrorNote = ({ error }: { error: string | null }) => (error ? <div className="notice error" role="alert">{error}</div> : null);

export function PageHead({ eyebrow, title, children }: { eyebrow: ReactNode; title: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1></div>
      <div className="row">{children}</div>
    </header>
  );
}

export function KeyValues({ data }: { data: Record<string, unknown> }) {
  const entries = Object.entries(data ?? {});
  if (!entries.length) return <div className="muted">Not provided</div>;
  return (
    <dl className="kv">
      {entries.map(([k, v]) => (
        <div key={k} style={{ display: "contents" }}><dt>{label(k)}</dt><dd>{formatValue(v)}</dd></div>
      ))}
    </dl>
  );
}

export function formatValue(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number") return v > 9999 ? v.toLocaleString() : String(v);
  if (Array.isArray(v)) return v.length ? v.map(formatValue).join("; ") : "none";
  if (typeof v === "object") return Object.entries(v as object).map(([k, x]) => `${label(k)}: ${formatValue(x)}`).join(", ");
  return String(v);
}

export const Pager = ({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) => (
  <div className="pager">
    <span className="muted small">{total} record(s) · page {page} of {Math.max(1, Math.ceil(total / pageSize))}</span>
    <button className="tiny" disabled={page <= 1} onClick={() => onPage(page - 1)}>← Previous</button>
    <button className="tiny" disabled={page * pageSize >= total} onClick={() => onPage(page + 1)}>Next →</button>
  </div>
);

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [ink, setInk] = useState({ left: 0, width: 0 });
  useLayoutEffect(() => {
    const el = ref.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (el) setInk({ left: el.offsetLeft, width: el.offsetWidth });
  }, [value, tabs.length, tabs.map((t) => String(t.label)).join()]);
  return (
    <div className="tabs" role="tablist" ref={ref}>
      {tabs.map((t) => <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? "on" : ""} onClick={() => onChange(t.id)}>{t.label}</button>)}
      <span className="ink" style={ink} aria-hidden />
    </div>
  );
}

/** A number that counts up when it appears. Screen readers get the final value straight away. */
export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setShown(value); return; }
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 1100);
      setShown(Math.round(value * (1 - Math.pow(1 - t, 4))));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <><span aria-hidden="true">{shown}</span><span className="sr-only">{value}</span></>;
}

export const Aurora = () => <div className="aurora" aria-hidden="true"><i /><i /><i /></div>;

export function Overlay({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); previous?.focus?.(); };
  }, [onClose]);
  return (<><div className="scrim" onClick={onClose} />{children}</>);
}
