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
        <div><span className="wordmark">Underwriting Assistant</span><br /><small style={{ color: "var(--hero-dim)" }}>{options?.org_name ?? ""} insurance operations</small></div>
        <div>
          <h1 className="rise">Every file,<em>fully explained.</em></h1>
          <p className="rise" style={{ ["--i" as any]: 3 }}>Sixteen written checks, answers that show their sources, and decisions made by people. A demonstration of how an underwriting desk could work, on made-up data only.</p>
        </div>
        <ul><li>Deterministic rules</li><li>Cited answers</li><li>Two-person approval</li><li>Tamper-evident record</li></ul>
      </section>
      <section className="signin-form">
        <h2>Who is at the desk?</h2>
        {down && <div className="notice error">{down}</div>}
        {options?.quick_login && options.accounts.map((a: any, i: number) => (
          <button className="person rise" style={{ ["--i" as any]: i }} key={a.username} disabled={!!busy} onClick={() => enter("/auth/quick-login", { username: a.username }, a.username)}>
            <i className={`avatar ${["evidence", "pass", "review", "evidence", "pass"][i % 5]}`} aria-hidden>{a.display_name[0]}</i>
            <span><strong>{a.display_name}</strong><small>{ROLE_BLURB[a.username] ?? a.role}</small></span>
            <b>{a.authority_level ? `Authority ${a.authority_level}` : "No authority"}</b>
          </button>
        ))}
        <details style={{ marginTop: 14 }} open={options && !options.quick_login}>
          <summary className="small muted" style={{ cursor: "pointer" }}>Sign in with username and password</summary>
          <form className="stack" style={{ marginTop: 10 }} onSubmit={(e: FormEvent) => { e.preventDefault(); enter("/auth/login", { username, password }, "pw"); }}>
            <input placeholder="Username, e.g. processor.demo" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" aria-label="Username" />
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
  "processor.demo": "Prepares files and requests evidence", "underwriter.demo": "Approves clean files · proposes declines",
  "senior.demo": "Decides referred files", "supervisor.demo": "Second approver · reopen · reset", "admin.demo": "Administration",
};
