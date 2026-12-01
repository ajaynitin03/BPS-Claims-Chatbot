import { ReactNode, useState } from "react";

/**
 * The left-hand pane: a training copy of EWL. Screens follow the client's wireframes ("Screens & process flow").
 * Like the real system it lets the trainee click anything. Right or wrong is decided only on the server.
 */
type Send = (action: string, value?: any) => Promise<any>;
type Props = { data: any; me: string; callouts?: Record<string, string[]>; send: Send; locked: boolean };

const FINDINGS: Record<string, { q: string; action: string; options: [string, string][] }> = {
  member_number: { q: "Member Number: does the supporting document match the member account?", action: "decision.member_number", options: [["match", "The numbers match"], ["mismatch", "The numbers do not match"]] },
  member_revalidated: { q: "After the rescan, does the Member Number in the document match the member account?", action: "decision.member_number_revalidated", options: [["match", "It matches now"], ["mismatch", "It still does not match"]] },
  active_policy: { q: "Is there an active VPP policy that is eligible for renewal?", action: "decision.active_policy", options: [["yes", "Yes, an active VPP policy exists"], ["no", "No active VPP policy"]] },
  address_match: { q: "Does the policy address match the physical address?", action: "decision.address_match", options: [["match", "The addresses match"], ["mismatch", "The addresses do not match"]] },
  policy_status: { q: "Does the policy status reflect a successful renewal?", action: "decision.policy_status", options: [["renewed", "Yes, it shows renewed"], ["not_renewed", "No, it does not"]] },
};
const CALLOUT_SCREENS: Record<string, string[]> = {
  worklist: ["1"], workitem: ["2"], channel: ["4"], member: ["5"], options: ["6"], property: ["7"], items: ["8"], rating: ["9", "12"],
  launcher: ["9b"], iso: ["10", "11"], verify: ["13"], confirm: ["14"], odocList: ["15"], odocDetail: ["16"], odocForm: ["17"], odocDone: ["18"],
};
const line = (a: any) => `${a.line1}, ${a.city}, ${a.state} - ${a.zip}`;
const blankAddress = { line1: "", city: "", state: "", country: "US", zip: "" };

export default function Ewl({ data, me, callouts, send, locked }: Props) {
  const [screen, setScreen] = useState("desktop");
  const [notice, setNotice] = useState<string | null>(null);
  const [activity, setActivity] = useState("");
  const [searched, setSearched] = useState(false);
  const [sel, setSel] = useState<any>(null);
  const [docOpen, setDocOpen] = useState(false);
  const [docNo, setDocNo] = useState<string>(data.document.member_no);
  const [rescanned, setRescanned] = useState(false);
  const [channel, setChannel] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [answered, setAnswered] = useState<Record<string, string>>({});
  const [prop, setProp] = useState<any>({ ...data.addresses.policy, always_use: "Yes" });
  const [iso, setIso] = useState<any>({ ...blankAddress });
  const [isoResult, setIsoResult] = useState<any>(null);
  const [isoOpened, setIsoOpened] = useState(false);
  const [rating, setRating] = useState<any>({ fire_department: "", fire_department_distance: "", home_exterior_construction: "", no_of_families: "", modified_protection_class: "" });
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("");
  const [odoc, setOdoc] = useState<any>(null);
  const [odocForm, setOdocForm] = useState<any>({ was_modified: "", processed_nar: "", notes: "" });
  const [action, setAction] = useState("Complete");
  const [modal, setModal] = useState<"" | "letter" | "ticket" | "pend">("");
  const [ticket, setTicket] = useState<any>({ member_no: "", policy_no: "", error_message: "", description: "" });
  const [days, setDays] = useState("2");
  const [menu, setMenu] = useState<"" | "letters" | "support">("");

  const act = async (a: string, v?: any) => (await send(a, v))?.effect ?? {};
  const co = (key: string): string[] => (callouts ? (CALLOUT_SCREENS[key] ?? []).flatMap((id) => callouts[id] ?? []) : []);
  const go = (s: string) => { setNotice(null); setMenu(""); setScreen(s); };
  const blocked = () => { if (pending) { setNotice("Record your finding first. The question is at the bottom of the screen."); return true; } return false; };
  const rows = (data.worklist.rows as any[]).filter((r) => !activity || r.activity === activity);
  const inApp = !["desktop", "home"].includes(screen);
  const conversant = ["member", "options", "property", "items", "rating", "launcher", "iso", "verify", "confirm", "odocList", "odocDetail", "odocForm", "odocDone"].includes(screen);

  async function record(key: string, result: string) {
    await act(FINDINGS[key].action, { result });
    setAnswered((a) => ({ ...a, [key]: result }));
    if (key === "member_number") {
      setPending(result === "match" ? "active_policy" : null);
      if (result !== "match") setNotice("The numbers do not match. Open the document from the top bar and follow the KC.");
    } else if (key === "member_revalidated") setPending("active_policy");
    else setPending(null);
  }

  async function rescan() {
    const eff = await act("document.rescan");
    if (eff.document_member_no) setDocNo(eff.document_member_no);
    setRescanned(true);
    if (answered.member_number === "mismatch" && !answered.member_revalidated) setPending("member_revalidated");
  }

  const callout = (k: string) => <>{co(k).map((c, i) => <div className="callout" key={i}>{c}</div>)}</>;

  const cv = (children: ReactNode, tabs?: boolean) => {
    const m = data.member;
    return (
      <div className="cv">
        <div className="cv-head">
          <div><label>Member no.</label><b>{m.number}</b></div>
          <div><label>Member name</label><b>{m.name}</b></div>
          <div><label>Partnership (yrs)</label><b>{m.partnership_years} years</b></div>
          <div><label>Status</label><b>{m.status}</b></div>
        </div>
        <div className="cv-body">
          <nav className="cv-left" aria-label="Member">
            <div className="cv-nav">
              <button className="ghost" onClick={() => void act("nav.profile")}>Profile</button>
              <button className={["odocList", "odocDetail", "odocForm", "odocDone"].includes(screen) ? "on" : "ghost"} onClick={async () => { if (blocked()) return; await act("odoc.open"); go("odocList"); }}>ODOC</button>
              <button className="ghost" onClick={() => void act("nav.activity")}>Activity</button>
            </div>
            <h4>Member information</h4>
            <dl>
              <dt>Name</dt><dd>{m.name}</dd><dt>Age</dt><dd>{m.age}</dd><dt>Member no.</dt><dd>{m.number}</dd>
              <dt>Mailing address</dt><dd>{line(data.addresses.mailing)}</dd>
              <dt>Physical address</dt><dd>{line(data.addresses.physical)}</dd>
            </dl>
          </nav>
          <section className="cv-main">
            {tabs && (
              <div className="cv-tabs" role="tablist">
                <button role="tab" aria-selected={screen !== "iso"} className={screen !== "iso" ? "on" : ""} onClick={() => go(["launcher", "iso"].includes(screen) ? "rating" : screen)}>VPP Servicing Application</button>
                {isoOpened && <button role="tab" aria-selected={screen === "iso"} className={screen === "iso" ? "on" : ""} onClick={() => go("iso")}>P&amp;C ISO Property Location</button>}
                <button className="plus" aria-label="Open the app launcher" onClick={async () => { await act("launcher.open"); go("launcher"); }}>+</button>
              </div>
            )}
            {children}
          </section>
        </div>
      </div>
    );
  };

  const addr = (v: any, set: (x: any) => void) => (
    <div className="grid2">
      {([["line1", "Address line 1"], ["city", "City"], ["state", "State"], ["country", "Country"], ["zip", "Zipcode"]] as const).map(([k, l]) => (
        <label key={k}>{l}<input value={v[k] ?? ""} onChange={(e) => set({ ...v, [k]: e.target.value })} /></label>
      ))}
    </div>
  );

  // ---- screens ---------------------------------------------------------------------------------------
  let body: ReactNode = null;
  if (screen === "desktop") {
    body = (
      <div className="desk">
        <p className="muted">Training desktop. Start the task from here.</p>
        <div className="icons">
          <button className="icon" onClick={async () => { await act("ewl.open"); go("home"); }}><b>EWL</b><span>Enterprise Work List</span></button>
          <button className="icon dim" onClick={() => void act("nav.other")}><b>Mail</b><span>Not needed</span></button>
          <button className="icon dim" onClick={() => void act("nav.other")}><b>Notes</b><span>Not needed</span></button>
        </div>
      </div>
    );
  } else if (screen === "home") {
    body = (
      <div className="home">
        <h3>EWL</h3>
        <div className="tiles">
          <button className="tile" onClick={async () => { await act("worklist.open"); go("worklist"); }}><b>Process Worklist</b><span>Enterprise Worklist</span></button>
          {["Reports", "Case search", "Administration"].map((t) => <button key={t} className="tile dim" onClick={() => void act("nav.other")}><b>{t}</b><span>Not needed for this task</span></button>)}
        </div>
      </div>
    );
  } else if (screen === "worklist") {
    body = (
      <div className="wl">
        <h3>Enterprise Worklist</h3>
        <div className="filters">
          <label>Tab<select defaultValue="Activity"><option>Activity</option><option>Queue</option></select></label>
          <label>Activity
            <select value={activity} onChange={(e) => setActivity(e.target.value)}>
              <option value="">All</option>
              {data.worklist.activities.map((a: string) => <option key={a}>{a}</option>)}
            </select>
          </label>
          <button className="go" aria-label="Search" onClick={async () => { await act("worklist.search", { activity }); setSearched(true); }}>Search</button>
        </div>
        {callout("worklist")}
        {searched && (
          <table className="wl-table">
            <thead><tr><th>Case#</th><th>Activity name</th><th>Member#</th><th>Assigned to</th><th>Status</th><th>Due date</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.case_no}>
                  <td>{r.case_no}</td>
                  <td><button className="link" onClick={async () => {
                    await act("worklist.select_item", { case_no: r.case_no });
                    if (r.member_no !== data.member.number) { setNotice("This work item is not part of the practice case. Go back and pick the one assigned to you."); return; }
                    setSel(r); go("workitem");
                  }}>{r.activity}</button></td>
                  <td>{r.member_no}</td><td>{r.assigned_to === "__ME__" ? me : r.assigned_to ?? "—"}</td><td>{r.status}</td><td>{r.due}</td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={6} className="muted">No work found.</td></tr>}
            </tbody>
          </table>
        )}
      </div>
    );
  } else if (screen === "workitem") {
    body = (
      <div className="wi">
        <h3>Enterprise Worklist · Work item details</h3>
        <dl className="kv">
          <dt>Member no.</dt><dd><button className="link" onClick={async () => { await act("account.open"); go("channel"); }}>{data.member.number}</button></dd>
          <dt>Case no.</dt><dd>{sel?.case_no ?? "—"}</dd>
          <dt>Activity</dt><dd>{sel?.activity ?? "—"}</dd>
          <dt>Creation date</dt><dd>{data.work_item.created}</dd>
          <dt>Due date</dt><dd>{data.work_item.due}</dd>
          <dt>History</dt><dd className="muted">Case created by system · Case assigned to {me}</dd>
        </dl>
        <p><button className="link" onClick={async () => { await act("document.open"); setDocOpen(true); }}>Document attached</button></p>
        {callout("workitem")}
        <div className="take">
          <label>Take action
            <select value={action} onChange={(e) => setAction(e.target.value)}>{["Complete", "Modify", "Cancel", "Pend"].map((a) => <option key={a}>{a}</option>)}</select>
          </label>
          <button className="primary" disabled={locked} onClick={async () => {
            if (action === "Pend") { setModal("pend"); return; }
            await act("worklist.take_action", { action });
            setNotice(`Action "${action}" applied.`);
          }}>Apply</button>
        </div>
      </div>
    );
  } else if (screen === "channel") {
    body = (
      <div className="wi">
        <h3>Conversant · How is the member being contacted?</h3>
        <fieldset><legend>Channel</legend>
          {["Telephone Inbound", "Telephone Outbound", "Voicemail", "Internal"].map((c) => (
            <label key={c} className="radio"><input type="radio" name="channel" checked={channel === c} onChange={() => setChannel(c)} />{c}</label>
          ))}
        </fieldset>
        <fieldset><legend>Contact</legend><label className="radio"><input type="radio" name="who" defaultChecked />{data.member.name}</label><label className="radio"><input type="radio" name="who" />Other</label></fieldset>
        {callout("channel")}
        <button className="primary" disabled={!channel} onClick={async () => { await act("account.channel", { channel }); setPending(answered.member_number ? null : "member_number"); go("member"); }}>Continue</button>
      </div>
    );
  } else if (screen === "member") {
    body = cv(<>
        <h3>Member Summary</h3>
        <h4>Products</h4>
        <ul className="products">
          {data.products.map((p: any) => (
            <li key={p.name} className={p.status !== "Active" ? "off" : ""}>
              <button className="link" onClick={async () => { if (blocked()) return; await act(p.name.startsWith("VPP") ? "policy.open_vpp" : "nav.policy"); if (p.name.startsWith("VPP")) go("options"); else setNotice("This is not the policy for this work item."); }}>{p.name}</button>
              <span>{p.number} · {p.policy_ref}</span><span>{p.address}</span><span className="tag plain">{p.status}</span>
            </li>
          ))}
        </ul>
        {callout("member")}
      </>);
  } else if (screen === "options") {
    body = cv(<>
        <h3>VPP Servicing Application</h3>
        <div className="opts">
          {["Option 1", "Option 2", "Option 3", "Option 4", "Option 5", "Option 6", "Option 7"].map((o) => <button key={o} className="opt" onClick={() => void act("nav.option")}>&gt;&gt; {o}</button>)}
          <button className="opt hot" onClick={async () => { await act("vpp.renew"); setPending(answered.address_match ? null : "address_match"); go("property"); }}>&gt;&gt; Renew</button>
        </div>
        {callout("options")}
      </>, true);
  } else if (screen === "property") {
    body = cv(<>
        <h3>Property location</h3>
        {addr(prop, setProp)}
        <fieldset><legend>Always use this address at renewal</legend>
          {["Yes", "No"].map((y) => <label key={y} className="radio"><input type="radio" name="always" checked={prop.always_use === y} onChange={() => setProp({ ...prop, always_use: y })} />{y}</label>)}
        </fieldset>
        {callout("property")}
        <div className="btns"><button onClick={() => go("options")}>Previous</button><button className="primary" onClick={async () => { if (blocked()) return; await act("property.update", prop); go("items"); }}>Next</button></div>
      </>, true);
  } else if (screen === "items") {
    body = cv(<>
        <h3>Item description</h3>
        {[1, 2, 3].map((n) => <label key={n}>Item {n}<input disabled placeholder="—" /></label>)}
        {callout("items")}
        <div className="btns"><button onClick={() => go("property")}>Previous</button><button className="primary" onClick={async () => { await act("items.next"); go("rating"); }}>Next</button></div>
      </>, true);
  } else if (screen === "rating") {
    body = cv(<>
        <h3>Rating factors</h3>
        {error && <div className="notice error" role="alert">{error}</div>}
        <div className="grid2">
          {([["fire_department", "Fire department"], ["fire_department_distance", "Fire department distance (miles)"], ["home_exterior_construction", "Home exterior construction"], ["no_of_families", "No. of families"], ["modified_protection_class", "Modified protection class"]] as const).map(([k, l]) => (
            <label key={k}>{l}<input value={rating[k]} onChange={(e) => setRating({ ...rating, [k]: e.target.value })} /></label>
          ))}
        </div>
        {callout("rating")}
        <div className="btns"><button onClick={() => go("items")}>Previous</button><button className="primary" onClick={async () => {
          const eff = await act("rating.update", rating);
          if (eff.error) { setError(eff.error); return; }
          setError(null); go("verify");
        }}>Next</button></div>
      </>, true);
  } else if (screen === "launcher") {
    body = cv(<>
        <h3>App launcher</h3>
        <ul className="apps">
          {data.apps.map((a: string) => (
            <li key={a}><button className={a.startsWith("P&C") ? "hot" : ""} onClick={async () => {
              await act("launcher.select", { app: a });
              if (a.startsWith("P&C")) { setIsoOpened(true); go("iso"); } else { setNotice("That application is not needed for this task."); go("rating"); }
            }}>&gt;&gt; {a}</button></li>
          ))}
        </ul>
        {callout("launcher")}
      </>, true);
  } else if (screen === "iso") {
    body = cv(<>
        <h3>P&amp;C ISO Property Location</h3>
        {addr(iso, setIso)}
        {callout("iso")}
        <div className="btns"><button className="primary" onClick={async () => { const eff = await act("iso.lookup", iso); setIsoResult(eff.results ?? { not_found: true }); }}>Continue</button></div>
        {isoResult && (isoResult.not_found
          ? <div className="notice warn">No property found for that address. Check what you typed.</div>
          : <dl className="kv iso"><dt>Inquiry details</dt><dd />
              <dt>Fire department</dt><dd>{isoResult.fire_department}</dd>
              <dt>Fire department distance</dt><dd>{isoResult.fire_department_distance} miles</dd>
              <dt>Modified protection class</dt><dd>{isoResult.modified_protection_class}</dd></dl>)}
      </>, true);
  } else if (screen === "verify") {
    body = cv(<>
        <h3>Verification</h3>
        <dl className="kv">
          <dt>Address</dt><dd>{line(prop)}</dd><dt>Always use this address at renewal</dt><dd>{prop.always_use}</dd>
          <dt>Fire department</dt><dd>{rating.fire_department}</dd><dt>Fire department distance</dt><dd>{rating.fire_department_distance}</dd>
          <dt>Home exterior construction</dt><dd>{rating.home_exterior_construction}</dd><dt>No. of families</dt><dd>{rating.no_of_families}</dd>
          <dt>Modified protection class</dt><dd>{rating.modified_protection_class}</dd>
        </dl>
        {callout("verify")}
        <div className="btns"><button onClick={() => go("rating")}>Previous</button><button className="primary" onClick={async () => { const eff = await act("renewal.submit"); setStatus(eff.policy_status ?? ""); setPending("policy_status"); go("confirm"); }}>Submit</button></div>
      </>, true);
  } else if (screen === "confirm") {
    body = cv(<>
        <h3>Confirmation</h3>
        <div className="done">All changes are complete</div>
        <dl className="kv"><dt>Policy status</dt><dd><b>{status}</b></dd></dl>
        {callout("confirm")}
      </>, true);
  } else if (screen === "odocList") {
    body = cv(<>
        <h3>ODOC</h3>
        <table className="wl-table"><thead><tr><th>ODOC</th><th>Process name</th><th>Date</th></tr></thead>
          <tbody>{data.odocs.map((o: any) => (
            <tr key={o.id}><td><button className="link" onClick={async () => { await act("odoc.select", { odoc_id: o.id }); setOdoc(o); go("odocDetail"); }}>ODOC {o.id}</button></td><td>{o.process}</td><td>{o.date}</td></tr>
          ))}</tbody></table>
        {callout("odocList")}
      </>);
  } else if (screen === "odocDetail") {
    body = cv(<>
        <h3>ODOC {odoc?.id}</h3>
        <p className="mono">PLXXXX, {odoc?.date}</p>
        <p className="muted">{odoc?.process}</p>
        {callout("odocDetail")}
        <button className="primary" onClick={async () => { await act("nav.odoc_continue"); go("odocForm"); }}>Continue</button>
      </>);
  } else if (screen === "odocForm") {
    body = cv(<>
        <h3>ODOC {odoc?.id} · Update</h3>
        <dl className="kv"><dt>Template</dt><dd>{odoc?.process}</dd><dt>Summary</dt><dd>{odoc?.process}</dd><dt>Policy no.</dt><dd>{data.document.policy_no}</dd><dt>NAR Reason</dt><dd>{data.document.nar_reason}</dd></dl>
        {([["was_modified", "Was it modified?"], ["processed_nar", "Did you process NAR?"]] as const).map(([k, l]) => (
          <fieldset key={k}><legend>{l}</legend>{["Yes", "No"].map((y) => <label key={y} className="radio"><input type="radio" name={k} checked={odocForm[k] === y} onChange={() => setOdocForm({ ...odocForm, [k]: y })} />{y}</label>)}</fieldset>
        ))}
        <label>Notes<textarea rows={4} value={odocForm.notes} onChange={(e) => setOdocForm({ ...odocForm, notes: e.target.value })} /></label>
        {callout("odocForm")}
        <div className="btns"><button className="primary" onClick={async () => { await act("odoc.submit", odocForm); go("odocDone"); }}>Submit</button></div>
      </>);
  } else if (screen === "odocDone") {
    body = cv(<>
        <div className="done">ODOC has been updated!</div>
        {callout("odocDone")}
        <button onClick={async () => { await act("nav.worklist"); go("workitem"); }}>Close</button>
      </>);
  }

  return (
    <div className="ewl" aria-label="EWL">
      <div className="ewl-bar">
        <b>EWL</b>
        {inApp && (
          <>
            <button className="ghost" onClick={async () => { await act("nav.home"); go("home"); }}>Home</button>
            <button className="ghost" onClick={async () => { await act("nav.worklist"); go(sel ? "workitem" : "worklist"); }}>Enterprise Worklist</button>
          </>
        )}
        <span className="grow" />
        {sel && <button className="ghost" onClick={() => setDocOpen((o) => !o)}>Document</button>}
        {conversant && (
          <div className="menu">
            <button className="ghost" onClick={() => setMenu(menu === "letters" ? "" : "letters")}>Letters ▾</button>
            {menu === "letters" && <div className="menu-list"><button onClick={() => { setMenu(""); setModal("letter"); }}>Reach Us Out</button><button onClick={() => { setMenu(""); void act("nav.letter"); setNotice("That letter is not needed for this task."); }}>Welcome letter</button></div>}
          </div>
        )}
        {inApp && (
          <div className="menu">
            <button className="ghost" onClick={() => setMenu(menu === "support" ? "" : "support")}>Support ▾</button>
            {menu === "support" && <div className="menu-list"><button onClick={() => { setMenu(""); setTicket({ member_no: "", policy_no: "", error_message: "", description: "" }); setModal("ticket"); }}>Raise IT ticket</button></div>}
          </div>
        )}
      </div>
      {notice && <div className="notice warn small" role="status">{notice}</div>}
      <div className="ewl-body">{body}</div>

      {docOpen && (
        <aside className="docview" aria-label="Supporting document">
          <header><b>Supporting document</b><button className="tiny" onClick={() => setDocOpen(false)}>Close</button></header>
          <dl className="kv">
            <dt>Member no.</dt><dd className="mono">{docNo}</dd><dt>Address</dt><dd>{data.document.address}</dd><dt>Policy no.</dt><dd>{data.document.policy_no}</dd>
            <dt>Expiration date</dt><dd>{data.document.expiration}</dd><dt>NAR Reason</dt><dd>{data.document.nar_reason}</dd>
            <dt>Other details</dt><dd>Home exterior construction: {data.document.other_details.home_exterior_construction}<br />No. of families: {data.document.other_details.no_of_families}</dd>
          </dl>
          <button onClick={rescan}>Rescan document</button>
          {rescanned && <p className="small muted">Document rescanned and indexed again.</p>}
        </aside>
      )}

      {pending && (
        <div className="tray" role="group" aria-label="Record your finding">
          <b>Record your finding</b>
          <span>{FINDINGS[pending].q}</span>
          <div className="btns">{FINDINGS[pending].options.map(([v, l]) => <button key={v} onClick={() => void record(pending, v)}>{l}</button>)}</div>
        </div>
      )}

      {modal && (
        <div className="modal-back" role="dialog" aria-modal="true">
          <div className="modal">
            {modal === "letter" && (<>
              <h3>Reach Us Out letter</h3>
              <p>Generate and send the letter to {data.member.name} (member {data.member.number}).</p>
              <div className="btns"><button onClick={() => setModal("")}>Cancel</button><button className="primary" onClick={async () => { await act("letter.send", { letter: "Reach Us Out" }); setModal(""); setNotice("Letter generated and sent."); }}>Generate and send</button></div>
            </>)}
            {modal === "ticket" && (<>
              <h3>Raise an IT ticket</h3>
              <label>Member no.<input value={ticket.member_no} onChange={(e) => setTicket({ ...ticket, member_no: e.target.value })} /></label>
              <label>Policy no.<input value={ticket.policy_no} onChange={(e) => setTicket({ ...ticket, policy_no: e.target.value })} /></label>
              <label>Error message<textarea rows={2} value={ticket.error_message} onChange={(e) => setTicket({ ...ticket, error_message: e.target.value })} /></label>
              <label>Description<textarea rows={2} value={ticket.description} onChange={(e) => setTicket({ ...ticket, description: e.target.value })} /></label>
              <div className="btns"><button onClick={() => setModal("")}>Cancel</button><button className="primary" onClick={async () => { const eff = await act("ticket.raise", ticket); setModal(""); setNotice(`Ticket ${eff.ticket_no ?? ""} created.`); }}>Submit ticket</button></div>
            </>)}
            {modal === "pend" && (<>
              <h3>Pend the work item</h3>
              <label>Business days<select value={days} onChange={(e) => setDays(e.target.value)}>{["1", "2", "3", "4", "5"].map((d) => <option key={d}>{d}</option>)}</select></label>
              <div className="btns"><button onClick={() => setModal("")}>Cancel</button><button className="primary" onClick={async () => { await act("worklist.pend", { business_days: Number(days) }); setModal(""); setNotice(`Work item pended for ${days} business days.`); }}>Pend</button></div>
            </>)}
          </div>
        </div>
      )}
    </div>
  );
}
