import "@fontsource-variable/newsreader";
import "@fontsource-variable/newsreader/wght-italic.css";
import "@fontsource-variable/instrument-sans";
import "@fontsource/ibm-plex-mono/500.css";
import "@fontsource/ibm-plex-mono/600.css";
import { Component, Fragment, ReactNode, StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, toast, useAction } from "./api";
import { CommandPalette, Tour } from "./components/Overlays";
import { AppContext, ErrorNote } from "./components/ui";
import ApplicationDetail from "./pages/ApplicationDetail";
import Applications from "./pages/Applications";
import Assistant from "./pages/Assistant";
import Audit from "./pages/Audit";
import { ClaimDetail, Claims } from "./pages/Claims";
import Dashboard from "./pages/Dashboard";
import Knowledge from "./pages/Knowledge";
import Network from "./pages/Network";
import Simulator, { SimResult, SimRun } from "./pages/Simulator";
import ReviewDesk from "./pages/ReviewDesk";
import SignIn from "./pages/SignIn";
import "./styles/theme.css";
import "./styles/app.css";
import "./styles/motion.css";
import "./styles/professional.css";

const TRAINING: [string, [string, string][]] = ["Training", [["/simulator", "Simulator"]]];
const NAV: [string, [string, string][]][] = [
  ["Work", [["/", "Overview"], ["/applications", "Applications"], ["/reviews", "Review desk"], ["/claims", "Claims"]]],
  ["Reference", [["/knowledge", "Knowledge"], ["/network", "Rules"], ["/audit", "Audit log"]]],
];

const PALETTES = ["noir", "professional", "pastel"];
const storedPalette = () => { try { const p = localStorage.getItem("palette"); return p && PALETTES.includes(p) ? p : "noir"; } catch { return "noir"; } };
const stored = () => { try { return localStorage.getItem("theme"); } catch { return null; } };

function App() {
  const [user, setUser] = useState<any>(undefined); // undefined = checking, null = signed out
  const [meta, setMeta] = useState<any>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [overlay, setOverlay] = useState<"palette" | "tour" | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [theme, setTheme] = useState(stored() ?? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  const [palette, setPalette] = useState(storedPalette);
  const nextPalette = () => setPalette(PALETTES[(PALETTES.indexOf(palette) + 1) % PALETTES.length]);
  const paletteName = palette.replace(/^./, (c) => c.toUpperCase());
  const location = useLocation();
  const navigate = useNavigate();
  const reset = useAction();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("theme", theme); } catch { /* private window */ }
  }, [theme]);
  useEffect(() => {
    document.documentElement.dataset.palette = palette;
    try { localStorage.setItem("palette", palette); } catch { /* private window */ }
  }, [palette]);
  useEffect(() => { api("/auth/session").then((s) => setUser(s.user)).catch(() => setUser(null)); }, []);
  useEffect(() => {
    const out = () => setUser(null);
    const show = (e: Event) => setMessage((e as CustomEvent).detail);
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOverlay("palette"); } };
    window.addEventListener("signed-out", out);
    window.addEventListener("toast", show);
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("signed-out", out); window.removeEventListener("toast", show); window.removeEventListener("keydown", key); };
  }, []);
  useEffect(() => { if (!message) return; const t = setTimeout(() => setMessage(null), 4200); return () => clearTimeout(t); }, [message]);

  const refreshCounts = useCallback(() => {
    api("/dashboard").then((d) => setCounts({ "/reviews": d.pending_approvals + d.human_review + d.open_flags })).catch(() => {});
  }, []);
  useEffect(() => { if (user) { api("/meta").then(setMeta).catch(() => {}); refreshCounts(); } }, [user, refreshCounts]);
  useEffect(() => { window.scrollTo({ top: 0 }); }, [location.pathname]);
  const close = useCallback(() => setOverlay(null), []);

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
    if (r) { toast("Demo data restored to its starting state."); navigate("/"); refreshCounts(); setTimeout(() => window.location.reload(), 700); }
  }
  const canReset = user.role === "supervisor" || user.role === "admin";

  // The assistant is its own full-screen place, outside the workbench frame.
  if (location.pathname.startsWith("/assistant")) {
    return (
      <AppContext.Provider value={{ meta, user, refreshCounts }}>
        <Assistant user={user} theme={theme} onToggleTheme={() => setTheme(theme === "dark" ? "light" : "dark")} palette={paletteName} onNextPalette={nextPalette} />
        {message && <div className="toast" role="status">{message}</div>}
      </AppContext.Provider>
    );
  }

  // The simulator's working view is full screen: EWL on the left, Confluence on the right.
  if (/^\/simulator\/[^/]+$/.test(location.pathname)) {
    return (
      <AppContext.Provider value={{ meta, user, refreshCounts }}>
        <Routes><Route path="/simulator/:ref" element={<SimRun />} /></Routes>
        {message && <div className="toast" role="status">{message}</div>}
      </AppContext.Provider>
    );
  }

  return (
    <AppContext.Provider value={{ meta, user, refreshCounts }}>
      {banner}
      <div className="shell">
        <aside className="rail">
          <div className="brand"><div><b>Underwriting<br />Assistant</b><span>{meta?.org_name ?? "USSA"} insurance operations</span></div></div>
          <nav className="nav" aria-label="Main">
            <NavLink to="/assistant" className="feature">Assistant<span aria-hidden>→</span></NavLink>
            {(user.role === "trainee" ? [TRAINING] : user.role === "supervisor" || user.role === "admin" ? [TRAINING, ...NAV] : NAV).map(([group, links]) => (
              <Fragment key={group}>
                <h4>{group}</h4>
                {links.map(([to, text]) => <NavLink key={to} to={to} end={to === "/"}>{text}{counts[to] ? <em>{counts[to]}</em> : null}</NavLink>)}
              </Fragment>
            ))}
          </nav>
          <div className="rail-foot">
            <button onClick={() => setOverlay("tour")}>Demo guide</button>
            <button onClick={() => setOverlay("palette")}>Search <kbd className="mono">Ctrl K</kbd></button>
            <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Light appearance" : "Dark appearance"}</button>
            <button onClick={nextPalette}>Colours: {paletteName}</button>
            {canReset && <button disabled={!!reset.busy} onClick={resetData}>{reset.busy ? "Resetting…" : "Reset demo data"}</button>}
            <div className="persona"><b>{user.display_name}</b><span>{user.role} · authority {user.authority_level || "none"}</span></div>
            <button onClick={signOut}>Switch person</button>
          </div>
        </aside>
        <main className="main">
          <ErrorNote error={reset.error} />
          <div className="page" key={location.pathname}>
            <Routes>
              <Route path="/" element={user.role === "trainee" ? <Navigate to="/simulator" replace /> : <Dashboard />} />
              <Route path="/simulator" element={<Simulator />} />
              <Route path="/simulator/:ref/result" element={<SimResult />} />
              <Route path="/applications" element={<Applications />} />
              <Route path="/applications/:number" element={<ApplicationDetail />} />
              <Route path="/reviews" element={<ReviewDesk />} />
              <Route path="/claims" element={<Claims />} />
              <Route path="/claims/:number" element={<ClaimDetail />} />
              <Route path="/knowledge" element={<Knowledge />} />
              <Route path="/network" element={<Network />} />
              <Route path="/audit" element={<Audit />} />
              <Route path="*" element={<div className="empty">This page does not exist.</div>} />
            </Routes>
          </div>
        </main>
      </div>
      {overlay === "palette" && <CommandPalette onClose={close} />}
      {overlay === "tour" && <Tour onClose={close} />}
      {message && <div className="toast" role="status">{message}</div>}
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
