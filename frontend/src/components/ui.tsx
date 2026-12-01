import { createContext, ReactNode, useContext, useEffect, useState } from "react";

export const AppContext = createContext<{ meta: any; user: any; refreshCounts: () => void }>({ meta: null, user: null, refreshCounts: () => {} });
export const useAppContext = () => useContext(AppContext);

export const label = (v?: string | null) => (v ?? "").replaceAll("_", " ");
/** The server stores UTC and may send a time without a zone. Read those as UTC, not as the browser's local time. */
export const parseTime = (v: string) => new Date(/([zZ]|[+-]\d\d:?\d\d)$/.test(v) ? v : `${v}Z`);
export const when = (v?: string | null) => (v ? parseTime(v).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");

/** A status label. The word always says what it means; the colour only backs it up. */
export type Tone = "ok" | "warn" | "bad" | "info" | "neutral";
export const Tag = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => <span className={`tag ${tone}`}>{children}</span>;

export function State({ loading, error, empty, emptyText, children }: { loading?: boolean; error?: string | null; empty?: boolean | null; emptyText?: string; children?: ReactNode }) {
  if (error) return <div className="notice error" role="alert">{error}</div>;
  if (loading && !children) return <div aria-busy="true" aria-label="Loading"><div className="skeleton" style={{ width: "62%" }} /><div className="skeleton" /><div className="skeleton" style={{ width: "81%" }} /></div>;
  if (empty) return <div className="empty">{emptyText ?? "Nothing here yet."}</div>;
  return <>{children}</>;
}

export const ErrorNote = ({ error }: { error: string | null }) => (error ? <div className="notice error" role="alert">{error}</div> : null);

export function PageHead({ title, subtitle, children }: { title: ReactNode; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
      {children && <div className="row">{children}</div>}
    </header>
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
    <span className="muted small">{total} record{total === 1 ? "" : "s"} · page {page} of {Math.max(1, Math.ceil(total / pageSize))}</span>
    <button className="tiny" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
    <button className="tiny" disabled={page * pageSize >= total} onClick={() => onPage(page + 1)}>Next</button>
  </div>
);

export function Overlay({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); previous?.focus?.(); };
  }, [onClose]);
  return (<><div className="scrim" onClick={onClose} />{children}</>);
}

/** A number that counts up once when it appears. Screen readers get the final value straight away. */
export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setShown(value); return; }
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 900);
      setShown(Math.round(value * (1 - Math.pow(1 - t, 3))));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <><span aria-hidden="true">{shown}</span><span className="sr-only">{value}</span></>;
}
