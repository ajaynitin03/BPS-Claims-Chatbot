import { useEffect, useState } from "react";
import { api } from "../api";

type Step = { step: number; text?: string; branches?: { if: string; then: string[]; continue_to?: number }[] };

/** "I'm on step N": the step in front of the person, with next and back, and shortcuts to ask the assistant about it. */
export default function StepWalker({ onAsk, onClose, disabled }: { onAsk: (text: string) => void; onClose: () => void; disabled: boolean }) {
  const [kcs, setKcs] = useState<{ doc_id: string; title: string }[]>([]);
  const [kcId, setKcId] = useState("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [i, setI] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/knowledge").then((docs: any[]) => {
      const list = docs.filter((d) => d.structured && d.status === "approved");
      setKcs(list);
      if (list[0]) setKcId(list[0].doc_id);
    }).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (!kcId) return;
    api(`/kc/${kcId}`).then((k) => { setSteps(k.steps); setI(0); setError(null); }).catch((e) => setError(e.message));
  }, [kcId]);

  const s = steps[i];
  const next = steps[i + 1];
  return (
    <div className="walker" role="region" aria-label="Step by step">
      <div className="walker-top">
        <select value={kcId} onChange={(e) => setKcId(e.target.value)} aria-label="Knowledge Center article">
          {kcs.map((k) => <option key={k.doc_id} value={k.doc_id}>{k.title.length > 60 ? k.title.slice(0, 58) + "…" : k.title}</option>)}
        </select>
        <button type="button" className="tiny" onClick={onClose}>Close</button>
      </div>
      {error && <div className="notice error">{error}</div>}
      {s && (
        <>
          <div className="walker-step">
            <div className="walker-nav">
              <button type="button" className="tiny" disabled={i === 0} onClick={() => setI(i - 1)} aria-label="Previous step">← Back</button>
              <label className="small">I'm on step
                <select value={i} onChange={(e) => setI(Number(e.target.value))}>{steps.map((x, n) => <option key={x.step} value={n}>{x.step}</option>)}</select>
              </label>
              <button type="button" className="tiny" disabled={!next} onClick={() => setI(i + 1)} aria-label="Next step">Next →</button>
            </div>
            {s.text && <p>{s.text}</p>}
            {s.branches?.map((b, n) => (
              <p key={n} className="small"><b>If</b> {b.if}{b.then.length > 0 && <> <b>then</b> {b.then.join(" ")}</>}{b.continue_to && <> <i>Continue to Step {b.continue_to}.</i></>}</p>
            ))}
          </div>
          <div className="walker-ask">
            <button type="button" disabled={disabled} onClick={() => onAsk(`Explain step ${s.step} of ${kcId} in simple words. I have never done it.`)}>Explain this step</button>
            {s.branches?.length ? <button type="button" disabled={disabled} onClick={() => onAsk(`What if the condition in step ${s.step} of ${kcId} is not met? What do I do?`)}>What if it doesn't match?</button> : null}
            {next && <button type="button" disabled={disabled} onClick={() => onAsk(`What is step ${next.step} of ${kcId}?`)}>What comes next?</button>}
          </div>
        </>
      )}
    </div>
  );
}
