import { useEffect, useRef } from "react";
import "../styles/story.css";

type Story = { who: string; headline: string; briefing: string[]; case_note: string; moments: number };
type Moment = { id: string; speaker: string; prompt: string; choices: { id: string; text: string }[] };
type Feedback = { care: number; max: number; why: string; best: string | null };

/** Keeps keyboard focus inside the dialog and moves it to the first control when it opens. */
function useDialogFocus(open: boolean) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    box.current?.querySelector<HTMLElement>("button, input")?.focus();
    const trap = (e: KeyboardEvent) => {
      if (e.key !== "Tab" || !box.current) return;
      const items = Array.from(box.current.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled)"));
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", trap);
    return () => { document.removeEventListener("keydown", trap); previous?.focus?.(); };
  }, [open]);
  return box;
}

/** Who this case is about, before the first click. Read once, reopened from the header. */
export function StoryBriefing({ story, onClose }: { story: Story; onClose: () => void }) {
  const box = useDialogFocus(true);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);
  return (
    <div className="story-scrim" role="presentation">
      <div className="story-card" role="dialog" aria-modal="true" aria-labelledby="story-title" ref={box}>
        <p className="story-kicker">Before you begin</p>
        <h2 id="story-title">{story.headline}</h2>
        <p className="story-who">{story.who}</p>
        {story.briefing.map((p, i) => <p key={i}>{p}</p>)}
        {story.case_note && <blockquote className="story-note"><span>Note on the work item</span>{story.case_note}</blockquote>}
        <p className="story-small">There will be {story.moments} moments where you choose what to say or do. They are scored on their own and never change whether you pass.</p>
        <div className="story-actions"><button className="primary" onClick={onClose}>Start the case</button></div>
      </div>
    </div>
  );
}

/** A decision about the person, not the process. Must be answered to carry on. */
export function StoryMoment({ moment, feedback, busy, onChoose, onContinue }: {
  moment: Moment; feedback: Feedback | null; busy: boolean; onChoose: (choice: string) => void; onContinue: () => void;
}) {
  const box = useDialogFocus(true);
  const verdict = !feedback ? "" : feedback.care >= feedback.max ? "Well handled." : feedback.care > 0 ? "Reasonable, with a better way." : "This would make things harder for them.";
  return (
    <div className="story-scrim" role="presentation">
      <div className="story-card" role="dialog" aria-modal="true" aria-labelledby="moment-title" ref={box}>
        <p className="story-kicker">{moment.speaker || "A moment in the case"}</p>
        <h2 id="moment-title" className="story-prompt">{moment.prompt}</h2>
        {!feedback ? (
          <ul className="story-choices">
            {moment.choices.map((c) => (
              <li key={c.id}><button disabled={busy} onClick={() => onChoose(c.id)}><b>{c.id.toUpperCase()}</b><span>{c.text}</span></button></li>
            ))}
          </ul>
        ) : (
          <div className={`story-reply care-${feedback.care >= feedback.max ? "top" : feedback.care > 0 ? "mid" : "low"}`} role="status">
            <b>{verdict}</b>
            <p>{feedback.why}</p>
            {feedback.best && <p className="story-better"><span>A kinder way to say it</span>{feedback.best}</p>}
            <div className="story-actions"><button className="primary" onClick={onContinue}>Back to the case</button></div>
          </div>
        )}
      </div>
    </div>
  );
}

/** The care result on the result page. Reported on its own. */
export function CareSection({ care }: { care: any }) {
  return (
    <section className="panel story-result">
      <header><h2>The person behind the case</h2><span className="story-badge">{care.label}</span></header>
      <p className="story-who">{care.who} · {care.headline}</p>
      <p className="small muted">How you handled the person scores here, separately. It never changes whether you passed.</p>
      <ol className="story-moments">
        {care.moments.map((m: any) => (
          <li key={m.id} className={`m-${m.answered ? (m.care >= m.max ? "top" : m.care > 0 ? "mid" : "low") : "none"}`}>
            <p className="story-q">{m.prompt}</p>
            {m.answered ? <p><span className="story-tag">You chose</span>{m.chosen}</p> : <p className="muted">You did not answer this moment.</p>}
            <p className="small">{m.why}</p>
            {(!m.answered || m.care < m.max) && <p className="small story-better"><span>A kinder way to say it</span>{m.best}</p>}
          </li>
        ))}
      </ol>
      <blockquote className="story-purpose">{care.purpose}<footer>{care.closing}</footer></blockquote>
    </section>
  );
}
