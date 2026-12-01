import { FormEvent, useEffect, useState } from "react";
import { api, useAction } from "../api";
import { Aurora, ErrorNote } from "../components/ui";

export default function SignIn({ onSignedIn }: { onSignedIn: (user: any) => void }) {
  const [options, setOptions] = useState<any>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const [down, setDown] = useState<string | null>(null);

  useEffect(() => { api("/auth/options").then(setOptions).catch((e) => setDown(e.message)); }, []);

  const enter = async (path: string, json: object, id: string) => {
    const r = await run(id, () => api(path, { method: "POST", json }));
    if (r) onSignedIn((r as any).user);
  };

  return (
    <div className="signin">
      <section className="signin-art">
        <Aurora />
        <div><span className="wordmark">KC Trainer</span><br /><small style={{ color: "var(--hero-dim)" }}>{options?.org_name ?? ""} insurance operations</small></div>
        <div>
          <h1 className="rise">Learn the process,<em>the right way.</em></h1>
          <p className="rise" style={{ ["--i" as any]: 3 }}>Practise a work item in a simulated EWL beside the Knowledge Center, and ask an assistant that answers only from the KC and shows the step it used. Made-up data only.</p>
        </div>
        <ul><li>KC-based simulator</li><li>Scored attempts</li><li>Cited answers</li><li>Tamper-evident record</li></ul>
      </section>
      <section className="signin-form">
        <h2>Who is at the desk?</h2>
        {down && <div className="notice error">{down}</div>}
        {options?.quick_login && options.accounts.map((a: any, i: number) => (
          <button className="person rise" style={{ ["--i" as any]: i }} key={a.username} disabled={!!busy} onClick={() => enter("/auth/quick-login", { username: a.username }, a.username)}>
            <i className={`avatar ${["evidence", "pass", "review", "evidence", "pass"][i % 5]}`} aria-hidden>{a.display_name[0]}</i>
            <span><strong>{a.display_name}</strong><small>{ROLE_BLURB[a.username] ?? a.role}</small></span>
            <b>{a.role}</b>
          </button>
        ))}
        <details style={{ marginTop: 14 }} open={options && !options.quick_login}>
          <summary className="small muted" style={{ cursor: "pointer" }}>Sign in with username and password</summary>
          <form className="stack" style={{ marginTop: 10 }} onSubmit={(e: FormEvent) => { e.preventDefault(); enter("/auth/login", { username, password }, "pw"); }}>
            <input placeholder="Username, e.g. trainee.demo" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" aria-label="Username" />
            <input placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" aria-label="Password" />
            <button className="primary" disabled={!!busy || !username || !password}>Sign in</button>
          </form>
        </details>
        <ErrorNote error={error} />
        <p className="small muted">Local demonstration sign-in. One-click accounts are for presentations; turn them off with <code>DEMO_QUICK_LOGIN=false</code>.</p>
      </section>
    </div>
  );
}

const ROLE_BLURB: Record<string, string> = {
  "trainee.demo": "Practises work items in the simulator", "processor.demo": "Asks the assistant while working",
  "underwriter.demo": "Asks the assistant while working", "senior.demo": "Asks the assistant while working",
  "supervisor.demo": "Sees every attempt · resets the demo", "admin.demo": "Administration",
};
