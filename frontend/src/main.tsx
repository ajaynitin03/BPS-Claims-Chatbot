import "@fontsource-variable/source-serif-4";
import "@fontsource-variable/source-sans-3";
import "./styles/app.css";
import "./styles/features.css";
import { Component, ReactNode, StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, toast, useAction } from "./api";
import { CommandPalette } from "./components/Overlays";
import { AppContext, ErrorNote } from "./components/ui";
import Academy from "./pages/Academy";
import AcademyQuiz from "./pages/AcademyQuiz";
import AcademyVideo from "./pages/AcademyVideo";
import Assistant from "./pages/Assistant";
import Certificate from "./pages/Certificate";
import Audit from "./pages/Audit";
import Knowledge from "./pages/Knowledge";
import Oversight from "./pages/Oversight";
import Simulator, { SimResult, SimRun } from "./pages/Simulator";
import SignIn from "./pages/SignIn";

const SIMULATOR_ROLES = ["trainee", "supervisor", "admin"];
const navFor = (role: string): [string, string][] => [
  ["/academy", "Academy"],
  ...(SIMULATOR_ROLES.includes(role) ? [["/simulator", "Simulator"] as [string, string]] : []),
  ["/assistant", "Assistant"], ["/knowledge", "Knowledge Center"],
  ...(role === "supervisor" || role === "admin" ? [["/team", "Team"] as [string, string]] : []),
  ...(role === "trainee" ? [] : [["/audit", "Audit log"] as [string, string]]),
];

function App() {
  const [user, setUser] = useState<any>(undefined); // undefined = checking, null = signed out
  const [meta, setMeta] = useState<any>(null);
  const [palette, setPalette] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const reset = useAction();

  useEffect(() => { api("/auth/session").then((s) => setUser(s.user)).catch(() => setUser(null)); }, []);
  useEffect(() => {
    const out = () => setUser(null);
    const show = (e: Event) => setMessage((e as CustomEvent).detail);
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(true); } };
    window.addEventListener("signed-out", out);
    window.addEventListener("toast", show);
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("signed-out", out); window.removeEventListener("toast", show); window.removeEventListener("keydown", key); };
  }, []);
  useEffect(() => { if (!message) return; const t = setTimeout(() => setMessage(null), 4200); return () => clearTimeout(t); }, [message]);

  const refreshCounts = useCallback(() => {}, []); // kept for pages that ask for a refresh
  useEffect(() => { if (user) api("/meta").then(setMeta).catch(() => {}); }, [user]);
  useEffect(() => { window.scrollTo({ top: 0 }); }, [location.pathname]);
  const close = useCallback(() => setPalette(false), []);

  const banner = <div className="banner">{meta?.designation ?? "Synthetic demonstration data — not actual USSA policy or underwriting rules."}</div>;
  if (user === undefined) return <>{banner}</>;
  if (!user) return <>{banner}<SignIn onSignedIn={setUser} /></>;

  async function signOut() {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    navigate("/");
  }
  async function resetData() {
    if (!window.confirm("Reset all synthetic demo data to the starting state? Changes made in this session will be lost (the audit trail is archived to disk).")) return;
    const r = await reset.run("reset", () => api("/admin/reset", { method: "POST" }));
    if (r) { toast("Demo data restored to its starting state."); navigate("/"); setTimeout(() => window.location.reload(), 700); }
  }
  const canReset = user.role === "supervisor" || user.role === "admin";
  const toasts = message && <div className="toast" role="status">{message}</div>;

  // The simulator's working view is full screen: EWL on the left, Confluence on the right.
  if (/^\/simulator\/[^/]+$/.test(location.pathname)) {
    return (
      <AppContext.Provider value={{ meta, user, refreshCounts }}>
        <Routes><Route path="/simulator/:ref" element={<SimRun />} /></Routes>
        {toasts}
      </AppContext.Provider>
    );
  }

  const inAssistant = location.pathname.startsWith("/assistant");
  return (
    <AppContext.Provider value={{ meta, user, refreshCounts }}>
      <div className={`frame${inAssistant ? " fixed" : ""}`}>
        {banner}
        <div className="shell">
          <aside className="rail">
            <NavLink to="/" className="product" aria-label="Home"><b>KC Trainer</b><span>{meta?.org_name ?? "USSA"} insurance operations</span></NavLink>
            <nav aria-label="Main">{navFor(user.role).map(([to, text]) => <NavLink key={to} to={to}>{text}</NavLink>)}</nav>
            <div className="rail-foot">
              <button className="rail-button" onClick={() => setPalette(true)}>Search <kbd>Ctrl K</kbd></button>
              {canReset && <button className="rail-button" disabled={!!reset.busy} onClick={resetData}>{reset.busy ? "Resetting…" : "Reset demo data"}</button>}
              <div className="persona"><span className="initial" aria-hidden>{user.display_name[0]}</span><span><b>{user.display_name}</b><small>{user.role}</small></span></div>
              <button className="rail-button" onClick={signOut}>Sign out</button>
            </div>
          </aside>
          <div className="content">
            <ErrorNote error={reset.error} />
            {inAssistant ? <Assistant user={user} /> : (
              <main className="main">
                <div className="page" key={location.pathname}>
                  <Routes>
                    <Route path="/" element={<Navigate to={SIMULATOR_ROLES.includes(user.role) ? "/simulator" : "/assistant"} replace />} />
                    <Route path="/academy" element={<Academy />} />
                    <Route path="/academy/video" element={<AcademyVideo />} />
                    <Route path="/academy/certificate" element={<Certificate />} />
                    <Route path="/academy/:kind" element={<AcademyQuiz />} />
                    <Route path="/simulator" element={<Simulator />} />
                    <Route path="/simulator/:ref/result" element={<SimResult />} />
                    <Route path="/knowledge" element={<Knowledge />} />
                    <Route path="/team" element={user.role === "supervisor" || user.role === "admin" ? <Oversight /> : <Navigate to="/" replace />} />
                    <Route path="/audit" element={<Audit />} />
                    <Route path="*" element={<div className="empty">This page does not exist.</div>} />
                  </Routes>
                </div>
              </main>
            )}
          </div>
        </div>
      </div>
      {palette && <CommandPalette onClose={close} />}
      {toasts}
    </AppContext.Provider>
  );
}

class ErrorScreen extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="main" role="alert">
        <div className="notice error">
          <h2>Something on this screen failed</h2>
          <p>{this.state.error.message}</p>
          <button className="primary" onClick={() => window.location.assign("/")}>Reload the app</button>
        </div>
      </div>
    );
  }
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorScreen>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </BrowserRouter>
    </ErrorScreen>
  </StrictMode>,
);
