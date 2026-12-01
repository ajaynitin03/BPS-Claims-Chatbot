import "./styles/app.css";
import { Component, ReactNode, StrictMode, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, toast, useAction } from "./api";
import { CommandPalette } from "./components/Overlays";
import { AppContext, ErrorNote } from "./components/ui";
import Assistant from "./pages/Assistant";
import Audit from "./pages/Audit";
import Knowledge from "./pages/Knowledge";
import Simulator, { SimResult, SimRun } from "./pages/Simulator";
import SignIn from "./pages/SignIn";

const SIMULATOR_ROLES = ["trainee", "supervisor", "admin"];
const navFor = (role: string): [string, string][] => [
  ...(SIMULATOR_ROLES.includes(role) ? [["/simulator", "Simulator"] as [string, string]] : []),
  ["/assistant", "Assistant"], ["/knowledge", "Knowledge Center"],
  ...(role === "trainee" ? [] : [["/audit", "Audit log"] as [string, string]]),
];

function UserMenu({ user, canReset, onReset, onSignOut, busy }: { user: any; canReset: boolean; onReset: () => void; onSignOut: () => void; busy: boolean }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div className="user-menu" ref={box}>
      <button className="user-button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="initial" aria-hidden>{user.display_name[0]}</span>
        <span className="who"><b>{user.display_name}</b><small>{user.role}</small></span>
      </button>
      {open && (
        <div className="menu-pop" role="menu">
          {canReset && <button role="menuitem" disabled={busy} onClick={() => { setOpen(false); onReset(); }}>Reset demo data</button>}
          <button role="menuitem" onClick={() => { setOpen(false); onSignOut(); }}>Sign out</button>
        </div>
      )}
    </div>
  );
}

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
        <header className="topbar">
          <NavLink to="/" className="product" aria-label="Home"><b>KC Trainer</b><span>{meta?.org_name ?? "USSA"} insurance operations</span></NavLink>
          <nav aria-label="Main">{navFor(user.role).map(([to, text]) => <NavLink key={to} to={to}>{text}</NavLink>)}</nav>
          <span className="grow" />
          <button className="search-button" onClick={() => setPalette(true)} aria-label="Search the Knowledge Center and pages">Search <kbd>Ctrl K</kbd></button>
          <UserMenu user={user} canReset={canReset} onReset={resetData} onSignOut={signOut} busy={!!reset.busy} />
        </header>
        <ErrorNote error={reset.error} />
        {inAssistant ? <Assistant user={user} /> : (
          <main className="main">
            <div className="page" key={location.pathname}>
              <Routes>
                <Route path="/" element={<Navigate to={SIMULATOR_ROLES.includes(user.role) ? "/simulator" : "/assistant"} replace />} />
                <Route path="/simulator" element={<Simulator />} />
                <Route path="/simulator/:ref/result" element={<SimResult />} />
                <Route path="/knowledge" element={<Knowledge />} />
                <Route path="/audit" element={<Audit />} />
                <Route path="*" element={<div className="empty">This page does not exist.</div>} />
              </Routes>
            </div>
          </main>
        )}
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
