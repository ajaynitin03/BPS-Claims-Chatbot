import { Fragment, useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import Confluence from "../sim/Confluence";
import Ewl from "../sim/Ewl";
import { CountUp, ErrorNote, PageHead, State, Tag, Tone, useAppContext, when } from "../components/ui";
import "../styles/simulator.css";

const MODES: [string, string, string][] = [
  ["guided", "Guided", "On-screen instructions from the KC and an explanation of every mistake."],
  ["practice", "Practice", "No instructions. You are told when something is not right and which KC step to re-read."],
  ["test", "Test", "No instructions and no feedback. You see your score at the end."],
];

/** Scenario list and past attempts. */
export default function Simulator() {
  const { user } = useAppContext();
  const navigate = useNavigate();
  const [everyone, setEveryone] = useState(false);
  const [mode, setMode] = useState("guided");
  const { data: sc, error, loading } = useApi("/sim/scenarios");
  const { data: mine, reload } = useApi(`/sim/sessions${everyone ? "?everyone=true" : ""}`);
  const action = useAction();
  const reviewer = user.role === "supervisor" || user.role === "admin";
  useEffect(() => { reload(); }, [everyone, reload]);
  const { data: lock } = useApi("/chat/status");

  async function start(scenario_id: string) {
    if (mode === "test" && !window.confirm("Start a Test? The assistant is switched off until you finish it, and you get no feedback until the end.")) return;
    const r = await action.run(scenario_id, () => api("/sim/sessions", { method: "POST", json: { scenario_id, mode } }));
    if (r) navigate(`/simulator/${r.ref}`);
  }
  const current = MODES.find(([k]) => k === mode)!;

  return (
    <>
      <PageHead title="Simulator" subtitle="Work a renewal in EWL with the Knowledge Center beside it, as you would at your desk." />
      <ErrorNote error={action.error} />
      {lock?.locked && <div className="notice warn" role="status">You have a Test in progress. The assistant stays off until you finish it. <Link to={`/simulator/${lock.test.ref}`}>Return to the test</Link></div>}
      <section className="panel">
        <header><h2>Start an exercise</h2></header>
        <div className="segmented" role="radiogroup" aria-label="Mode">
          {MODES.map(([k, t]) => <button key={k} role="radio" aria-checked={mode === k} className={mode === k ? "on" : ""} onClick={() => setMode(k)}>{t}</button>)}
        </div>
        <p className="small muted mode-note">{current[2]}{mode === "test" ? " The assistant is switched off until you finish." : ""}</p>
        <State loading={loading} error={error}>
          {sc && (
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Scenario</th><th className="hide-sm">KC</th><th className="hide-sm">Level</th><th /></tr></thead>
              <tbody>{sc.scenarios.map((s: any) => (
                <tr key={s.id}>
                  <td><b>{s.title}</b><div className="small muted">{s.description}</div></td>
                  <td className="mono nowrap hide-sm">{s.kc_id}</td>
                  <td className="nowrap hide-sm">{s.difficulty}</td>
                  <td className="right"><button className="primary" disabled={!!action.busy} onClick={() => start(s.id)}>{action.busy === s.id ? "Starting…" : "Start"}</button></td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </State>
      </section>
      <section className="panel flush">
        <header className="pad">
          <h2>{everyone ? "All attempts" : "My attempts"}</h2>
          {reviewer && <label className="check small"><input type="checkbox" checked={everyone} onChange={(e) => setEveryone(e.target.checked)} /> Show everyone</label>}
        </header>
        {mine && mine.sessions.length === 0 && <div className="empty">No attempts yet. Pick a scenario above to begin.</div>}
        {mine && mine.sessions.length > 0 && (
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Started</th>{everyone && <th>Trainee</th>}<th>Scenario</th><th>Mode</th><th>Score</th><th>Result</th></tr></thead>
            <tbody>{mine.sessions.map((s: any) => (
              <tr key={s.ref} className="clickable" tabIndex={0}
                onClick={() => navigate(s.status === "finished" ? `/simulator/${s.ref}/result` : `/simulator/${s.ref}`)}
                onKeyDown={(e) => { if (e.key === "Enter") navigate(s.status === "finished" ? `/simulator/${s.ref}/result` : `/simulator/${s.ref}`); }}>
                <td className="nowrap">{when(s.started_at)}</td>{everyone && <td>{s.display_name}</td>}<td>{s.scenario_title}</td><td className="cap">{s.mode}</td>
                <td className="mono">{s.score ?? "—"}</td>
                <td>{s.status !== "finished" ? <Tag tone="info">In progress</Tag> : <Tag tone={s.passed ? "ok" : "bad"}>{s.passed ? "Passed" : "Not passed"}</Tag>}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </section>
    </>
  );
}

/** The full-screen working view: EWL on the left, Confluence on the right. */
export function SimRun() {
  const { ref } = useParams();
  const navigate = useNavigate();
  const { user } = useAppContext();
  const [session, setSession] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<any>(null);
  const [progress, setProgress] = useState<any>(null);
  const [next, setNext] = useState<any>(null);
  const [wide, setWide] = useState(false);

  useEffect(() => {
    api(`/sim/sessions/${ref}`).then((s) => {
      if (s.status === "finished") navigate(`/simulator/${ref}/result`, { replace: true });
      setSession(s); setProgress(s.progress ?? null);
    }).catch((e) => setError(e.message));
  }, [ref, navigate]);

  const send = useCallback(async (action: string, value?: any) => {
    try {
      const r = await api(`/sim/sessions/${ref}/actions`, { method: "POST", json: { action, value: value ?? null } });
      if (!action.startsWith("kc.") && !action.startsWith("nav.")) { setFeedback(r.feedback ?? null); setNext(r.next ?? null); }
      if (r.progress) setProgress(r.progress);
      if (r.completed) navigate(`/simulator/${ref}/result`);
      return r;
    } catch (e) { setError((e as Error).message); return null; }
  }, [ref, navigate]);

  async function finish() {
    if (!window.confirm("Finish now? Anything you have not done will be marked as missed.")) return;
    try { await api(`/sim/sessions/${ref}/finish`, { method: "POST" }); navigate(`/simulator/${ref}/result`); } catch (e) { setError((e as Error).message); }
  }

  if (error && !session) return <div className="main"><ErrorNote error={error} /><Link to="/simulator">Back to the simulator</Link></div>;
  if (!session) return <div className="main" aria-busy="true"><div className="skeleton" /></div>;
  const mode = session.mode as string;

  return (
    <div className="sim-run">
      <header className="sim-top">
        <Link to="/simulator" className="back" onClick={(e) => { if (!window.confirm("Leave the exercise? Your attempt stays open and you can come back to it.")) e.preventDefault(); }}>Leave</Link>
        <div><b>{session.scenario.title}</b><span className="small muted"> · {session.kc_title}</span></div>
        <Tag tone={mode === "test" ? "bad" : mode === "practice" ? "warn" : "info"}>{mode === "test" ? "Test" : mode === "practice" ? "Practice" : "Guided"}</Tag>
        {progress && <span className="small muted">{progress.done} of {progress.total} checks reached</span>}
        <span className="grow" />
        {session.assistant_allowed
          ? <a href="/assistant" target="_blank" rel="noreferrer" className="small">Open the assistant</a>
          : <span className="small muted" title="The assistant is switched off until you finish this test.">Assistant is off during a test</span>}
        <button onClick={() => setWide(!wide)}>{wide ? "Show Confluence" : "Focus EWL"}</button>
        <button className="primary" onClick={finish}>Finish</button>
      </header>
      {error && <ErrorNote error={error} />}
      {feedback && (
        <div className={`notice ${feedback.level === "ok" ? "ok" : "warn"} sim-feedback`} role="status">
          <b>{feedback.message}</b>
          {feedback.expected && Object.keys(feedback.expected).length > 0 && <div className="small">Expected: {Object.entries(feedback.expected).map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`).join(" · ")}</div>}
          {feedback.kc?.map((k: any) => <div className="small" key={k.step}>KC step {k.step}: {k.text}</div>)}
        </div>
      )}
      {mode === "guided" && next && !feedback?.kc && <div className="sim-next small">Next: {next.label} <span className="muted">(KC step {next.kc.map((k: any) => k.step).join(", ")})</span></div>}
      <div className={`sim-split ${wide ? "wide" : ""}`}>
        <Ewl data={session.public} me={user.display_name} callouts={session.callouts} send={send} locked={false} />
        {!wide && <Confluence onLog={(a, v) => { void send(a, v); }} />}
      </div>
    </div>
  );
}

/** What the trainee got right, what they missed, and which KC step to re-read. */
export function SimResult() {
  const { ref } = useParams();
  const navigate = useNavigate();
  const { user } = useAppContext();
  const { data: r, error, loading } = useApi(`/sim/sessions/${ref}/result`);
  const action = useAction();
  const [open, setOpen] = useState<string | null>(null);
  const reviewer = user.role === "supervisor" || user.role === "admin";

  async function again() {
    const s = await action.run("again", () => api("/sim/sessions", { method: "POST", json: { scenario_id: r.scenario.id, mode: r.mode } }));
    if (s) navigate(`/simulator/${s.ref}`);
  }
  const mark: Record<string, [Tone, string]> = { correct: ["ok", "Correct"], partial: ["warn", "Partly"], incorrect: ["bad", "Wrong"], skipped: ["warn", "Skipped"], missed: ["bad", "Missed"] };

  return (
    <>
      <PageHead title="Result" subtitle={r ? `${r.scenario.title} · ${r.mode} mode` : undefined}>
        <button onClick={() => navigate("/simulator")}>Back to scenarios</button>
        {r && <button className="primary" disabled={!!action.busy} onClick={again}>Try again</button>}
      </PageHead>
      <ErrorNote error={action.error} />
      <State loading={loading} error={error}>
        {r && (
          <>
            <section className="panel sim-score">
              <div className={`big ${r.passed ? "pass" : "fail"}`}><CountUp value={r.score} /><small>/100</small></div>
              <div>
                <Tag tone={r.passed ? "ok" : "bad"}>{r.passed ? "Passed" : "Not passed"}</Tag>
                <p className="small">Pass mark {r.pass_mark}. {r.failed_on_critical ? "A critical step was not done correctly, so this attempt cannot pass whatever the score." : r.passed ? "Well done." : "The score is below the pass mark."}</p>
                <p className="small muted">{r.wrong_actions} action{r.wrong_actions === 1 ? "" : "s"} outside the process{r.penalty ? ` (−${r.penalty} points)` : ""} · {r.kc_lookups} KC lookup{r.kc_lookups === 1 ? "" : "s"} · {Math.round(r.duration_seconds / 60)} min</p>
              </div>
            </section>
            <section className="panel flush">
              <header className="pad"><h2>Step by step</h2><span className="small muted">Select a row to see the KC wording</span></header>
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Outcome</th><th>What the KC asks for</th><th>KC step</th><th>Points</th></tr></thead>
                <tbody>{r.items.map((i: any) => {
                  const [tone, word] = mark[i.status] ?? ["neutral", i.status];
                  const wrong = i.status !== "correct";
                  return (
                    <Fragment key={i.id}>
                      <tr className="clickable" tabIndex={0} onClick={() => setOpen(open === i.id ? null : i.id)} onKeyDown={(e) => { if (e.key === "Enter") setOpen(open === i.id ? null : i.id); }}>
                        <td><Tag tone={tone}>{word}</Tag></td>
                        <td>{i.label}{i.critical && <span className="critical">critical</span>}</td>
                        <td className="mono">{i.kc.map((k: any) => k.step).join(", ")}</td>
                        <td className="mono">{i.earned} / {i.weight}</td>
                      </tr>
                      {(open === i.id || wrong) && (
                        <tr className="detail"><td /><td colSpan={3}>
                          {wrong && <div className="small"><b>{i.status === "skipped" ? "You skipped this step." : i.status === "missed" ? "You did not get to this step." : "Not entered correctly."}</b>{Object.keys(i.expected).length > 0 && <> Expected {Object.entries(i.expected).map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`).join(" · ")}.</>}{Object.keys(i.entered).length > 0 && <> You entered {Object.entries(i.entered).map(([k, v]) => `${k.replaceAll("_", " ")}: ${String(v)}`).join(" · ")}.</>}</div>}
                          {i.kc.map((k: any) => <div className="small muted" key={k.step}>KC step {k.step}: {k.text}</div>)}
                        </td></tr>
                      )}
                    </Fragment>
                  );
                })}</tbody>
              </table></div>
            </section>
            {reviewer && r.assumptions?.length > 0 && (
              <section className="panel"><header><h2>Notes for trainers</h2></header>
                <p className="small muted">The simulator makes these assumptions. Confirm them with the client.</p>
                <ul className="small">{r.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></section>
            )}
          </>
        )}
      </State>
    </>
  );
}
