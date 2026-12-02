import { FormEvent, useEffect, useState } from "react";
import { api, useAction } from "../api";
import { ErrorNote } from "../components/ui";

const ROLE_BLURB: Record<string, string> = {
  "trainee.demo": "Practises work items in the simulator", "processor.demo": "Not part of the training",
  "underwriter.demo": "Not part of the training", "senior.demo": "Not part of the training",
  "supervisor.demo": "Reviews every attempt", "admin.demo": "Administration",
};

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
    <main className="signin">
      <section className="signin-hero">
        <span className="mark">KC Academy</span>
        <div>
          <h1>Learn the process, the right way.</h1>
          <p>Watch the training video, then practise real work items in a simulated EWL beside the Knowledge Center, and earn your certificate.</p>
        </div>
        <ul><li>Video lessons</li><li>KC-based simulator</li><li>Scored assessments</li><li>Certificate</li></ul>
      </section>
      <div className="signin-card">
        <h2>Who is at the desk?</h2>
        {down && <div className="notice error" role="alert">{down}</div>}
        {options?.quick_login && (
          <section>
            <ul className="accounts">
              {options.accounts.filter((a: any) => ["trainee", "supervisor", "admin"].includes(a.role)).map((a: any) => (
                <li key={a.username}>
                  <button disabled={!!busy} onClick={() => enter("/auth/quick-login", { username: a.username }, a.username)}>
                    <span className="initial" aria-hidden>{a.display_name[0]}</span>
                    <span><b>{a.display_name}</b><small>{ROLE_BLURB[a.username] ?? a.role}</small></span>
                    <em>{a.role}</em>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        <details open={options && !options.quick_login}>
          <summary>Sign in with a username and password</summary>
          <form className="stack" onSubmit={(e: FormEvent) => { e.preventDefault(); enter("/auth/login", { username, password }, "pw"); }}>
            <label className="field">Username<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" /></label>
            <label className="field">Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label>
            <button className="primary" disabled={!!busy || !username || !password}>Sign in</button>
          </form>
        </details>
        <ErrorNote error={error} />
        <p className="small muted" style={{ marginTop: 18 }}>Local demonstration sign-in with made-up data. Account shortcuts can be turned off with <code>DEMO_QUICK_LOGIN=false</code>.</p>
      </div>
    </main>
  );
}
