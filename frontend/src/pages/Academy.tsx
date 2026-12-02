import { Link, useNavigate } from "react-router-dom";
import { api, useAction, useApi } from "../api";
import { ErrorNote, PageHead, State, Tag, when } from "../components/ui";
import "../styles/academy.css";

export const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** The learner's path through the course: video, check, practice, final, certificate. Each step opens when the last is done. */
export default function Academy() {
  const { data: me, error, loading, reload } = useApi("/academy/me");
  const nav = useNavigate();
  const action = useAction();
  async function start(kind: "check" | "final") {
    const a = await action.run(kind, () => api("/academy/attempts", { method: "POST", json: { kind } }));
    if (a) nav(`/academy/${kind}`);
  }
  return (
    <>
      <PageHead title={me?.course.title ?? "Academy"} subtitle={me ? `${me.course.level} course. ${me.course.summary}` : undefined} />
      <State loading={loading} error={error}>
        {me && (
          <>
            <ol className="journey" aria-label="Your progress">
              {me.steps.map((s: any, i: number) => (
                <li key={s.key} className={`${s.done ? "done" : ""}${me.current === s.key ? " now" : ""}`} aria-current={me.current === s.key ? "step" : undefined}>
                  <span className="dot">{s.done ? "✓" : i + 1}</span><span>{s.label}</span>
                </li>
              ))}
            </ol>
            <ErrorNote error={action.error} />
            <div className="academy-grid">
              <section className={`panel acard${me.current === "video" ? " current" : ""}`}>
                <header><h2>1. Watch the video</h2>{me.watch.done ? <Tag tone="ok">Done</Tag> : me.watch.percent > 0 ? <Tag tone="info">{me.watch.percent}% watched</Tag> : <Tag>Not started</Tag>}</header>
                <p>{mmss(me.course.duration_seconds)} minutes, {me.course.chapters.length} chapters. Every step of the KC, shown in EWL and Conversant, with the exits you must recognise. You need {me.watch.required_percent}% watched; skipping ahead does not count.</p>
                <div className="bar" aria-label={`${me.watch.percent}% watched`}><i style={{ width: `${me.watch.percent}%` }} /></div>
                <div className="row"><Link className="button primary" to="/academy/video">{me.watch.percent ? (me.watch.done ? "Watch again" : `Continue from ${mmss(me.watch.position)}`) : "Start the video"}</Link></div>
              </section>

              <section className={`panel acard${me.current === "check" ? " current" : ""}${!me.unlocked.check ? " locked" : ""}`}>
                <header><h2>2. Knowledge check</h2>{me.check.passed ? <Tag tone="ok">Passed {me.check.best}%</Tag> : me.check.attempts ? <Tag tone="warn">Best {me.check.best}%</Tag> : <Tag>Not taken</Tag>}</header>
                <p>{me.course.check.questions_per_attempt} quick questions on what the video taught. Pass mark {me.course.pass_mark}%. Take it as often as you like; the questions change each time.</p>
                {!me.unlocked.check && <p className="why">{me.locked_reason.check}</p>}
                <div className="row"><button className="primary" disabled={!me.unlocked.check || !!action.busy} onClick={() => start("check")}>{me.check.active_ref ? "Resume the check" : me.check.attempts ? "Take it again" : "Start the check"}</button></div>
              </section>

              <section className={`panel acard${me.current === "practice" ? " current" : ""}${!me.unlocked.practice ? " locked" : ""}`}>
                <header><h2>3. Practise in the simulator</h2>{me.practice.done ? <Tag tone="ok">Done</Tag> : <Tag>{me.practice.required.filter((r: any) => r.passed).length} of {me.practice.required.length}</Tag>}</header>
                <p>Work real cases in EWL and Conversant with the KC beside you. Pass each required case in <b>Test</b> mode ({me.course.pass_mark}% or more) to open the final assessment.</p>
                <ul className="cases">
                  {me.practice.required.map((r: any) => <li key={r.scenario_id}><span className={r.passed ? "tick" : "open"}>{r.passed ? "✓" : "○"}</span>{r.title}{r.best != null && <small> best {r.best}%</small>}</li>)}
                </ul>
                {me.practice.recommended.length > 0 && <p className="fine">Also recommended: {me.practice.recommended.map((r: any) => r.title).join(", ")}.</p>}
                {!me.unlocked.practice && <p className="why">{me.locked_reason.practice}</p>}
                <div className="row"><Link className={`button${me.unlocked.practice ? " primary" : ""}`} to="/simulator" aria-disabled={!me.unlocked.practice} onClick={(e) => { if (!me.unlocked.practice) e.preventDefault(); }}>Open the simulator</Link></div>
              </section>

              <section className={`panel acard${me.current === "final" ? " current" : ""}${!me.unlocked.final ? " locked" : ""}`}>
                <header><h2>4. Final assessment</h2>{me.final.passed ? <Tag tone="ok">Passed {me.final.best}%</Tag> : me.final.attempts ? <Tag tone="warn">Best {me.final.best}%</Tag> : <Tag>Not taken</Tag>}</header>
                <p>{me.course.final.questions_per_attempt} questions across every stage of the process, {me.course.final.minutes} minutes. Pass mark {me.course.pass_mark}%. Up to {me.course.final.max_attempts_per_day} attempts a day.</p>
                {!me.unlocked.final && <p className="why">{me.locked_reason.final}</p>}
                {me.unlocked.final && me.final.attempts_left_today !== null && <p className="fine">{me.final.attempts_left_today} attempt{me.final.attempts_left_today === 1 ? "" : "s"} left today.</p>}
                <div className="row"><button className="primary" disabled={!me.unlocked.final || !!action.busy || me.final.attempts_left_today === 0} onClick={() => start("final")}>{me.final.active_ref ? "Resume the final" : "Start the final"}</button></div>
              </section>

              <section className={`panel acard${me.current === "certificate" ? " current" : ""}${!me.certificate ? " locked" : ""}`}>
                <header><h2>5. Certificate</h2>{me.certificate ? <Tag tone="ok">Earned</Tag> : <Tag>Locked</Tag>}</header>
                {me.certificate
                  ? <p>Earned {when(me.certificate.issued_at)} with a final score of {me.certificate.score}%. Your supervisor can verify code <b>{me.certificate.code}</b>.</p>
                  : <p>Pass the final assessment to earn your certificate.</p>}
                <div className="row"><Link className="button primary" to="/academy/certificate" aria-disabled={!me.certificate} onClick={(e) => { if (!me.certificate) e.preventDefault(); }}>View certificate</Link></div>
              </section>
            </div>
            {me.course.story && (
              <section className="panel acard story-film">
                <header><h2>{me.course.story.title}</h2><Tag>Optional · {mmss(me.course.story.duration_seconds)}</Tag></header>
                <p>{me.course.story.summary}</p>
                <video controls preload="none" poster="/api/academy/story/poster" src="/api/academy/story" aria-label={me.course.story.title} />
              </section>
            )}
            <p className="fine" style={{ marginTop: 16 }}><button className="linklike" onClick={reload}>Refresh</button> The KC article this course teaches is {me.course.kc_id}. <Link to="/knowledge">Open it in the Knowledge Center</Link>.</p>
          </>
        )}
      </State>
    </>
  );
}
