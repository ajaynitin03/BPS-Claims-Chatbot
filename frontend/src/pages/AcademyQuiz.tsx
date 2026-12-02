import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, useApi } from "../api";
import { ErrorNote, PageHead, State, Tag } from "../components/ui";
import { mmss } from "./Academy";
import "../styles/academy.css";

type Option = { index: number; text: string };
type Question = { id: string; stage: string; text: string; options: Option[] };

/** A knowledge check or the final assessment. Answers are saved as you go, so a refresh loses nothing. */
export default function AcademyQuiz() {
  const { kind = "check" } = useParams();
  const nav = useNavigate();
  const { data: me } = useApi("/academy/me");
  const [attempt, setAttempt] = useState<any>(null);
  const [chosen, setChosen] = useState<Record<string, number>>({});
  const [at, setAt] = useState(0);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [left, setLeft] = useState<number | null>(null);
  const submitting = useRef(false);

  const begin = useCallback(async () => {
    setError(null);
    try {
      const a = await api("/academy/attempts", { method: "POST", json: { kind } });
      setAttempt(a); setChosen(a.chosen ?? {}); setAt(0); setReviewing(false);
    } catch (e) { setError((e as Error).message); }
  }, [kind]);
  useEffect(() => { if (kind !== "check" && kind !== "final") nav("/academy", { replace: true }); else void begin(); }, [begin, kind, nav]);

  const submit = useCallback(async () => {
    if (!attempt || submitting.current) return;
    submitting.current = true; setBusy(true);
    try { setAttempt(await api(`/academy/attempts/${attempt.ref}/submit`, { method: "POST" })); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); submitting.current = false; }
  }, [attempt]);

  useEffect(() => {
    if (!attempt?.deadline || attempt.status === "finished") { setLeft(null); return; }
    const end = new Date(attempt.deadline).getTime();
    const tick = () => { const s = Math.round((end - Date.now()) / 1000); setLeft(s); if (s <= 0) void submit(); };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [attempt?.deadline, attempt?.status, submit]);

  async function pick(q: Question, option: number) {
    setChosen((c) => ({ ...c, [q.id]: option }));
    try { await api(`/academy/attempts/${attempt.ref}/answer`, { method: "PUT", json: { question_id: q.id, option } }); setError(null); }
    catch (e) { setError((e as Error).message); }
  }

  const questions: Question[] = attempt?.questions ?? [];
  const q = questions[at];
  const answered = questions.filter((x) => chosen[x.id] !== undefined).length;
  const title = kind === "final" ? "Final assessment" : "Knowledge check";

  if (attempt?.status === "finished") return <Result attempt={attempt} title={title} kind={kind} me={me} onAgain={begin} />;

  return (
    <>
      <PageHead title={title} subtitle={`Pass mark ${attempt?.pass_mark ?? 80}%. ${kind === "final" ? "Answer from what you know; the video and the KC are for revising before you start." : "Take your time."}`}>
        {left !== null && <span className={`quiz-timer${left < 120 ? " low" : ""}`} role="timer" aria-label="Time left">{mmss(Math.max(0, left))} left</span>}
      </PageHead>
      <ErrorNote error={error} />
      <State loading={!attempt && !error}>
        {attempt && !reviewing && q && (
          <section className="panel quiz" aria-live="polite">
            <div className="quiz-top"><Tag tone="info">{q.stage}</Tag><span>Question {at + 1} of {questions.length}</span></div>
            <div className="dots" aria-hidden>{questions.map((x, i) => <i key={x.id} className={`${chosen[x.id] !== undefined ? "a" : ""}${i === at ? " c" : ""}`} />)}</div>
            <h2 className="qtext">{q.text}</h2>
            <div role="radiogroup" aria-label={q.text} className="opts">
              {q.options.map((o, i) => (
                <button key={o.index} role="radio" aria-checked={chosen[q.id] === o.index} className={`opt${chosen[q.id] === o.index ? " sel" : ""}`} onClick={() => pick(q, o.index)}>
                  <b>{"ABCD"[i]}</b><span>{o.text}</span>
                </button>
              ))}
            </div>
            <div className="row between">
              <button disabled={at === 0} onClick={() => setAt(at - 1)}>Previous</button>
              {at < questions.length - 1
                ? <button className="primary" onClick={() => setAt(at + 1)}>{chosen[q.id] === undefined ? "Skip for now" : "Next"}</button>
                : <button className="primary" onClick={() => setReviewing(true)}>Review answers</button>}
            </div>
          </section>
        )}
        {attempt && reviewing && (
          <section className="panel quiz">
            <h2>Check before you submit</h2>
            <p>{answered === questions.length ? "You have answered every question." : `${questions.length - answered} question${questions.length - answered === 1 ? " is" : "s are"} unanswered and will count as wrong.`}</p>
            <ol className="reviewlist">
              {questions.map((x, i) => (
                <li key={x.id}><button onClick={() => { setAt(i); setReviewing(false); }}><span>{i + 1}. {x.text}</span>{chosen[x.id] === undefined ? <Tag tone="warn">Unanswered</Tag> : <Tag tone="ok">Answered</Tag>}</button></li>
              ))}
            </ol>
            <div className="row between"><button onClick={() => setReviewing(false)}>Back to the questions</button><button className="primary" disabled={busy} onClick={() => void submit()}>{busy ? "Marking…" : "Submit for marking"}</button></div>
          </section>
        )}
      </State>
    </>
  );
}

function Result({ attempt, title, kind, me, onAgain }: { attempt: any; title: string; kind: string; me: any; onAgain: () => void }) {
  const r = attempt.result;
  const chapters = me?.course.chapters ?? [];
  const chapterFor = (steps: number[]) => chapters.find((c: any) => steps.some((s) => c.kc_steps.includes(s)));
  const wrong = useMemo(() => r.questions.filter((x: any) => !x.correct), [r]);
  return (
    <>
      <PageHead title={`${title}: result`}><Link className="button" to="/academy">Back to the course</Link></PageHead>
      <section className={`panel result ${attempt.passed ? "pass" : "fail"}`}>
        <div className="score" aria-label={`Score ${attempt.score} percent`}><b>{attempt.score}%</b><span>{r.right} of {r.total} right</span></div>
        <div>
          <h2>{attempt.passed ? "Passed" : "Not passed yet"}</h2>
          <p>{attempt.passed ? (kind === "final" ? "You have passed the final assessment." : "You can move on to practising in the simulator.")
            : `The pass mark is ${attempt.pass_mark}%. Revise the parts below and try again.`}</p>
          <div className="row">
            {attempt.passed ? <Link className="button primary" to={kind === "final" ? "/academy/certificate" : "/academy"}>{kind === "final" ? "See your certificate" : "Continue"}</Link>
              : <button className="primary" onClick={onAgain}>Try again</button>}
          </div>
        </div>
      </section>
      <section className="panel" style={{ marginTop: 16 }}>
        <h2>By stage of the process</h2>
        <ul className="stagebars">
          {r.stages.map((s: any) => <li key={s.stage}><span>{s.stage}</span><div className="bar"><i style={{ width: `${Math.round(100 * s.right / s.total)}%` }} /></div><small>{s.right}/{s.total}</small></li>)}
        </ul>
      </section>
      <section className="panel" style={{ marginTop: 16 }}>
        <h2>{wrong.length ? "What to revise" : "Every answer was right"}</h2>
        {wrong.length === 0 && <p>Nothing to revise. Well done.</p>}
        <ol className="review">
          {wrong.map((x: any) => {
            const ch = chapterFor(x.kc_steps);
            return (
              <li key={x.id}>
                <b>{x.text}</b>
                <p className="bad">{x.answered ? <>You chose: {x.your_answer}</> : "You did not answer this one."}</p>
                <p className="good">Right answer: {x.right_answer}</p>
                <p>{x.why}</p>
                <p className="fine">{x.kc_steps.length > 0 && <>KC step{x.kc_steps.length > 1 ? "s" : ""} {x.kc_steps.join(", ")}. </>}{ch && <Link to={`/academy/video?t=${ch.start}`}>Watch “{ch.title}” ({mmss(ch.start)})</Link>}</p>
              </li>
            );
          })}
        </ol>
      </section>
    </>
  );
}
