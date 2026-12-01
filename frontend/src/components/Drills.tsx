import { useState } from "react";
import { api, useAction } from "../api";
import { ErrorNote, Tag } from "./ui";

type Question = { id: string; prompt: string; context: string; options: string[]; kc_id: string; step: number };
type Marked = { correct: boolean; answer: number; explanation: string };

/** Short questions on the steps this person misses most. Not scored, nothing is stored. */
export default function Drills({ weak }: { weak: number[] }) {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [at, setAt] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [marked, setMarked] = useState<Marked | null>(null);
  const [right, setRight] = useState(0);
  const action = useAction();

  async function begin() {
    const r = await action.run("load", () => api("/sim/drills?count=5"));
    if (r) { setQuestions(r.questions); setAt(0); setPicked(null); setMarked(null); setRight(0); }
  }
  async function choose(i: number) {
    if (!questions || marked) return;
    setPicked(i);
    const r = await action.run("mark", () => api("/sim/drills/answer", { method: "POST", json: { id: questions[at].id, choice: i } }));
    if (r) { setMarked(r); if (r.correct) setRight((n) => n + 1); }
  }
  const finished = questions && at >= questions.length;
  const q = questions && !finished ? questions[at] : null;

  return (
    <section className="panel drills">
      <header>
        <h2>Quick drills</h2>
        {questions && <span className="small muted">{finished ? "Done" : `Question ${at + 1} of ${questions.length}`}</span>}
      </header>
      <ErrorNote error={action.error} />
      {!questions && (
        <>
          <p className="small muted">Five short questions from the KC. {weak.length ? `They start with the steps you miss most: ${weak.map((n) => `Step ${n}`).join(", ")}.` : "Finish an exercise and they will focus on the steps you miss."}</p>
          <button className="primary" disabled={!!action.busy} onClick={begin}>{action.busy === "load" ? "Loading…" : "Start a drill"}</button>
        </>
      )}
      {q && (
        <div className="drill" key={q.id}>
          <p className="drill-q">{q.prompt}</p>
          {q.context && <p className="small muted">Step {q.step} reads: {q.context}</p>}
          <div className="drill-options" role="radiogroup" aria-label="Answers">
            {q.options.map((o, i) => {
              const state = !marked ? (picked === i ? "pending" : "") : i === marked.answer ? "right" : picked === i ? "wrong" : "";
              return <button key={i} role="radio" aria-checked={picked === i} className={`drill-option ${state}`} disabled={!!marked || action.busy === "mark"} onClick={() => choose(i)}>{o}</button>;
            })}
          </div>
          {marked && (
            <div className={`notice ${marked.correct ? "ok" : "warn"}`} role="status">
              <b>{marked.correct ? "Correct." : "Not quite."}</b>
              <div className="small">{marked.explanation}</div>
              <button className="primary" style={{ marginTop: 10 }} onClick={() => { setAt(at + 1); setPicked(null); setMarked(null); }}>{at + 1 >= questions!.length ? "See result" : "Next question"}</button>
            </div>
          )}
        </div>
      )}
      {finished && (
        <div>
          <p><Tag tone={right >= questions!.length - 1 ? "ok" : "warn"}>{right} of {questions!.length} right</Tag></p>
          <p className="small muted">{right === questions!.length ? "Nothing to revise here." : "Re-read the steps in the explanations above, then try another set."}</p>
          <button onClick={begin}>Another set</button>
        </div>
      )}
    </section>
  );
}
