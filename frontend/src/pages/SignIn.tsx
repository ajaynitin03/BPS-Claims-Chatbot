import { FormEvent, useEffect, useState } from "react";
import { api, useAction } from "../api";
import { ErrorNote } from "../components/ui";

const ROLE_BLURB: Record<string, string> = {
  "trainee.demo": "Practises work items in the simulator", "processor.demo": "Uses the assistant while working",
  "underwriter.demo": "Uses the assistant while working", "senior.demo": "Uses the assistant while working",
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
      <div className="signin-card">
        <h1>KC Trainer</h1>
        <p className="muted">{options?.org_name ?? "USSA"} insurance operations. Practise a work item in the simulator and look up the Knowledge Center with the assistant.</p>
        {down && <div className="notice error" role="alert">{down}</div>}
        {options?.quick_login && (
          <section aria-labelledby="pick">
            <h2 id="pick">Choose an account</h2>
            <ul className="accounts">
              {options.accounts.map((a: any) => (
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
        <p className="small muted">Local demonstration sign-in. Account shortcuts can be turned off with <code>DEMO_QUICK_LOGIN=false</code>.</p>
      </div>
    </main>
  );
}
