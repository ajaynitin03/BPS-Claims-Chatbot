import { useEffect, useMemo, useRef, useState } from "react";
import { glyph, pretty, tone } from "./ui";

/** The 16 checks as a register. A new run fills in one check at a time; an early stop leaves the rest hatched. */
const SHORT_NAMES: Record<string, string> = {
  S01: "Fast-track gate", S02: "Completeness", S03: "Identity", S04: "Eligibility", S05: "Territory", S06: "Exposure",
  S07: "Ownership", S08: "Coverage", S09: "Prior insurance", S10: "Loss history", S11: "Risk data", S12: "Documents",
  S13: "Duplicates", S14: "Contradictions", S15: "Referral", S16: "Readiness",
};
const NOT_RUN = ["SKIPPED_EARLY_TERMINATION", "NOT_REACHED", "PENDING"];
const STEP_MS = 190;

export function CheckRegister({ executions, terminatedEarly, finalStatus, play, selected, onSelect, onDone, compact }: {
  executions: any[] | null; terminatedEarly?: boolean; finalStatus?: string; play: number; selected?: string | null;
  onSelect?: (id: string) => void; onDone?: () => void; compact?: boolean;
}) {
  const rows = useMemo(() => executions ?? Array.from({ length: 16 }, (_, i) => ({ scenario_id: `S${String(i + 1).padStart(2, "0")}`, sequence: i + 1, outcome: "PENDING", scenario_name: "" })), [executions]);
  const visited = useMemo(() => rows.map((e, i) => ({ e, i })).filter(({ e }) => !NOT_RUN.includes(e.outcome)), [rows]);
  const [step, setStep] = useState(visited.length);
  const done = useRef(onDone);
  done.current = onDone;
  const lastPlay = useRef(0);

  useEffect(() => {
    // results are computed instantly by the engine; filling them in one by one is presentation only.
    // `play` is the id of the run to show; it is only marked as shown once finished,
    // so a re-render (or React's development double-invoke) restarts it rather than stranding it
    if (!play || play === lastPlay.current) { setStep(visited.length); return; }
    const finish = () => { lastPlay.current = play; done.current?.(); };
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setStep(visited.length); finish(); return; }
    let n = 0;
    let after: ReturnType<typeof setTimeout> | undefined;
    setStep(0);
    const timer = setInterval(() => {
      n += 1;
      setStep(n);
      if (n >= visited.length) { clearInterval(timer); after = setTimeout(finish, 350); }
    }, STEP_MS);
    return () => { clearInterval(timer); clearTimeout(after); };
  }, [play, visited]);

  const reached = new Set(visited.slice(0, step).map((v) => v.i));
  const finished = step >= visited.length;
  const progress = !executions ? 0 : finished && terminatedEarly ? 100 : (Math.max(0, ...[...reached].map((i) => i + 1)) / rows.length) * 100;
  const status = !executions ? "Not yet run" : !finished ? `Checking ${Math.min(step + 1, visited.length)} of ${visited.length}`
    : terminatedEarly ? `${visited.length} of 16 run, stopped early` : `${visited.length} of 16 run`;

  return (
    <section className={`register ${compact ? "compact" : ""}`} aria-label={executions ? `Checks. Final status ${pretty(finalStatus)}` : "Checks, not yet run"}>
      <div className="register-head"><h2>The sixteen checks</h2><span role="status">{status}</span></div>
      <div className="register-line" aria-hidden><i style={{ width: `${progress}%` }} /></div>
      <div className="cells">
        {rows.map((e, i) => {
          const isReached = !!executions && reached.has(i);
          const skipped = !!executions && finished && NOT_RUN.includes(e.outcome);
          // S01 "FAIL" only means "not eligible for the express route" and is never shown as adverse
          const gate = e.scenario_id === "S01" && e.outcome === "FAIL";
          const outcome = gate ? "NOT_APPLICABLE" : e.outcome;
          const name = SHORT_NAMES[e.scenario_id] ?? e.scenario_name;
          const result = isReached ? (gate ? "Continue" : pretty(e.outcome)) : skipped ? "Skipped" : "";
          const className = `cell ${isReached ? `done ${tone(outcome)}` : ""} ${skipped ? "skipped" : ""} ${selected === e.scenario_id ? "selected" : ""}`;
          const content = (
            <>
              <span className="num">{i + 1}</span>
              <span className="name">{name}</span>
              <span className="result">{isReached && <i aria-hidden>{gate ? "→" : glyph(outcome)}</i>}{result}</span>
            </>
          );
          const label = `${e.scenario_id} ${name}: ${gate && isReached ? "fast track not met" : result || "not yet run"}`;
          return onSelect
            ? <button type="button" key={e.scenario_id} className={className} onClick={() => onSelect(e.scenario_id)} aria-label={label} aria-pressed={selected === e.scenario_id} title={e.reason ?? name}>{content}</button>
            : <div key={e.scenario_id} className={className} title={e.reason ?? name}>{content}</div>;
        })}
      </div>
      {!!executions && finished && <p className="register-end">{terminatedEarly ? "Finished early" : "All checks complete"}: {pretty(finalStatus)}.</p>}
    </section>
  );
}
