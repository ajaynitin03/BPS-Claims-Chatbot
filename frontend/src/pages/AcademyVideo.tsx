import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, useApi } from "../api";
import { PageHead, State, Tag } from "../components/ui";
import { mmss } from "./Academy";
import "../styles/academy.css";

const MAX_SPEED = 1.5;
type Chapter = { start: number; end: number; title: string; stage: string; kc_steps: number[]; kc: { step: number; text: string }[] };
type Cue = { start: number; end: number; text: string };

/** The course video. Watching is counted by the server from the player's heartbeats, so only time actually played counts. */
export default function AcademyVideo() {
  const { data: me, error } = useApi("/academy/me");
  const { data: tr } = useApi("/academy/transcript");
  const video = useRef<HTMLVideoElement>(null);
  const [tab, setTab] = useState<"chapters" | "transcript" | "kc">("chapters");
  const [now, setNow] = useState(0);
  const [watch, setWatch] = useState<any>(null);
  const [find, setFind] = useState("");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [fast, setFast] = useState(false); // told the speed was held at the most the server can count
  const resumed = useRef(false);
  const [params] = useSearchParams();
  const jump = Number(params.get("t"));

  const chapters: Chapter[] = me?.course.chapters ?? [];
  const cues: Cue[] = tr?.cues ?? [];
  useEffect(() => { if (me) setWatch(me.watch); }, [me]);

  const beat = useCallback(async (playing: boolean) => {
    const v = video.current;
    if (!v) return;
    try {
      setWatch(await api("/academy/video/heartbeat", { method: "POST", json: { position: Math.round(v.currentTime * 10) / 10, playing } }));
      setSaveError(null);
    } catch (e) { setSaveError((e as Error).message); }
  }, []);

  useEffect(() => {
    const id = setInterval(() => { const v = video.current; if (v && !v.paused && !v.ended) void beat(true); }, 5000);
    const hide = () => { if (document.hidden) void beat(false); };
    document.addEventListener("visibilitychange", hide);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", hide); };
  }, [beat]);

  const current = useMemo(() => {
    let i = 0;
    chapters.forEach((c, n) => { if (now + 0.5 >= c.start) i = n; });
    return i;
  }, [now, chapters]);
  const activeCue = useMemo(() => cues.findIndex((c) => now >= c.start && now < c.end + 0.5), [now, cues]);
  const shown = find.trim() ? cues.filter((c) => c.text.toLowerCase().includes(find.trim().toLowerCase())) : cues;
  /** The server counts at most 1.5x of real time, so a faster player would never reach the watch target. */
  const holdSpeed = () => {
    const v = video.current;
    if (v && v.playbackRate > MAX_SPEED) { v.playbackRate = MAX_SPEED; setFast(true); }
  };
  const go = (i: number) => { const c = chapters[i]; if (c) seek(c.start); };
  const seek = (t: number) => { const v = video.current; if (v) { v.currentTime = t; void v.play().catch(() => {}); } };
  const cue = useRef<HTMLButtonElement | null>(null);
  useEffect(() => { if (tab === "transcript" && !find) cue.current?.scrollIntoView({ block: "nearest" }); }, [activeCue, tab, find]);

  return (
    <>
      <PageHead title={me?.course.title ?? "Video"} subtitle="Watch it through once, then keep the Knowledge Center open beside you while you practise.">
        <Link className="button" to="/academy">Back to the course</Link>
      </PageHead>
      <State error={error} loading={!me}>
        {me && (
          <div className="player">
            <div className="stage-video">
              <video ref={video} controls preload="metadata" poster="/api/academy/poster" src="/api/academy/video"
                onLoadedMetadata={() => { const v = video.current; if (v && !resumed.current) { if (jump > 0) v.currentTime = jump; else if (me.watch.position > 5 && me.watch.position < me.course.duration_seconds - 10) v.currentTime = me.watch.position; } resumed.current = true; }}
                onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)}
                onRateChange={holdSpeed}
                onPause={() => void beat(false)} onEnded={() => void beat(false)} onPlay={() => void beat(true)}>
                Your browser cannot play this video.
              </video>
              <div className="watchbar">
                <div className="bar" aria-label={`${watch?.percent ?? 0}% watched`}><i style={{ width: `${watch?.percent ?? 0}%` }} /></div>
                <span>{watch?.done ? <Tag tone="ok">Video complete</Tag> : <>{watch?.percent ?? 0}% watched, {me.watch.required_percent}% needed</>}</span>
              </div>
              {saveError && <div className="notice error" role="alert">Your progress could not be saved: {saveError}</div>}
              {fast && <div className="notice" role="status">Speeds above {MAX_SPEED}× are not counted as watched, so the video is held at {MAX_SPEED}×.</div>}
              <div className="now">
                <span><Tag tone="info">{chapters[current]?.stage}</Tag> <b>{chapters[current]?.title}</b></span>
                <span className="chapter-nav">
                  <button type="button" onClick={() => go(current)} title="Back to the start of this chapter">Replay chapter</button>
                  <button type="button" disabled={current === 0} onClick={() => go(current - 1)}>Previous</button>
                  <button type="button" disabled={current >= chapters.length - 1} onClick={() => go(current + 1)}>Next</button>
                </span>
              </div>
              {chapters[current + 1] && <p className="fine up-next">Up next, {mmss(chapters[current + 1].start)}: {chapters[current + 1].title}</p>}
              {watch?.done && <div className="notice ok-note">You have finished the video. <Link to="/academy">Go on to the knowledge check.</Link></div>}
            </div>

            <aside className="side-panel" aria-label="Video guide">
              <div className="segmented" role="tablist" style={{ marginBottom: 10 }}>
                {(["chapters", "transcript", "kc"] as const).map((t) => (
                  <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t === "kc" ? "In the KC" : t[0].toUpperCase() + t.slice(1)}</button>
                ))}
              </div>
              {tab === "chapters" && (
                <ol className="chapters">
                  {chapters.map((c, i) => (
                    <li key={c.start} className={i === current ? "on" : ""}>
                      <button onClick={() => seek(c.start)} aria-label={`${c.title}, ${mmss(c.start)}`}>
                        <span className="t">{mmss(c.start)}</span><span><b>{c.title}</b><small>{c.stage}{c.kc_steps.length ? ` · KC ${c.kc_steps.length > 1 ? "steps" : "step"} ${c.kc_steps.join(", ")}` : ""}</small></span>
                      </button>
                    </li>
                  ))}
                </ol>
              )}
              {tab === "transcript" && (
                <>
                  <input type="search" placeholder="Search the transcript" value={find} onChange={(e) => setFind(e.target.value)} aria-label="Search the transcript" />
                  <ul className="transcript">
                    {shown.map((c) => {
                      const on = cues[activeCue] === c;
                      return <li key={c.start} className={on ? "on" : ""}><button ref={on ? cue : undefined} onClick={() => seek(c.start)}><span className="t">{mmss(c.start)}</span>{c.text}</button></li>;
                    })}
                    {!shown.length && <li className="fine">Nothing in the transcript matches.</li>}
                  </ul>
                </>
              )}
              {tab === "kc" && (
                <div className="kc-now">
                  {chapters[current]?.kc.length ? chapters[current].kc.map((k) => (
                    <div key={k.step} className="kc-step"><b>Step {k.step}</b><p>{k.text}</p></div>
                  )) : <p className="fine">This part of the video is background. The KC steps start at “Open the work item”.</p>}
                  <p className="fine"><Link to="/knowledge">Open the full article in the Knowledge Center</Link></p>
                </div>
              )}
            </aside>
          </div>
        )}
      </State>
    </>
  );
}
