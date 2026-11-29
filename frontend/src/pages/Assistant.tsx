import { ClipboardEvent, DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Attachment, Conversation, Message, streamReply } from "../components/assistant/chat";
import Checklist from "../components/assistant/Checklist";
import { Icon } from "../components/assistant/Icon";
import MessageView from "../components/assistant/MessageView";
import { Aurora, CountUp } from "../components/ui";
import "../styles/assistant.css";

const ATTEST_KEY = "assistant-synthetic-confirmed";
const confirmedBefore = () => { try { return localStorage.getItem(ATTEST_KEY) === "yes"; } catch { return false; } };

function groups(items: Conversation[]): [string, Conversation[]][] {
  const midnight = new Date().setHours(0, 0, 0, 0);
  const age = (c: Conversation) => midnight - new Date(c.updated_at).setHours(0, 0, 0, 0);
  const day = 86_400_000;
  const out: [string, Conversation[]][] = [
    ["Pinned", items.filter((c) => c.pinned)],
    ["Today", items.filter((c) => !c.pinned && age(c) <= 0)],
    ["Past week", items.filter((c) => !c.pinned && age(c) > 0 && age(c) <= 7 * day)],
    ["Older", items.filter((c) => !c.pinned && age(c) > 7 * day)],
  ];
  return out.filter(([, list]) => list.length);
}

type Props = { user: any; theme: string; onToggleTheme: () => void; palette: string; onNextPalette: () => void };

export default function Assistant({ user, theme, onToggleTheme, palette, onNextPalette }: Props) {
  const location = useLocation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const chatId = Number(location.pathname.split("/")[2]) || null;
  const caseRef = chatId ? null : params.get("case");

  const [list, setList] = useState<Conversation[]>([]);
  const [search, setSearch] = useState("");
  const [current, setCurrent] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [replying, setReplying] = useState<{ chat: number; reply: number | null } | null>(null);
  const [text, setText] = useState("");
  const [files, setFiles] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(0);
  const [attested, setAttested] = useState(confirmedBefore);
  const [held, setHeld] = useState<File[]>([]); // waiting for the synthetic-data confirmation
  const [error, setError] = useState<string | null>(null);
  const [panel, setPanel] = useState<{ message: number; n: number } | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [starters, setStarters] = useState<{ prompts: string[]; mode: string; model: string } | null>(null);
  const [renaming, setRenaming] = useState<{ id: number; title: string } | null>(null);
  const [today, setToday] = useState<{ key: string; title: string; tone: string; count: number; lines: string[]; question: string }[]>([]);

  const sheetKey = `assistant-checklist-${user.username}`;
  const [sheetId, setSheetId] = useState<number | null>(() => { try { return Number(localStorage.getItem(sheetKey)) || null; } catch { return null; } });
  const [guide, setGuide] = useState(() => window.innerWidth >= 1200); // open by default on a wide second screen
  const chooseSheet = useCallback((id: number | null) => {
    setSheetId(id);
    try { id ? localStorage.setItem(sheetKey, String(id)) : localStorage.removeItem(sheetKey); } catch { /* private window */ }
  }, [sheetKey]);

  const [sheetStamp, setSheetStamp] = useState(0);
  const sheetChanged = useCallback(() => setSheetStamp((n) => n + 1), []);

  const shown = useRef<number | null>(null); // which chat the message list belongs to
  const thread = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const input = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => {
    api(`/chat/conversations?q=${encodeURIComponent(search)}`).then((r) => setList(r.items)).catch((e) => setError(e.message));
  }, [search]);
  useEffect(() => { const t = setTimeout(refresh, search ? 250 : 0); return () => clearTimeout(t); }, [refresh, search]);
  useEffect(() => { api("/chat/starters").then(setStarters).catch(() => {}); }, []);
  // refreshed whenever the welcome screen is shown or a checklist changes
  useEffect(() => { if (!chatId) api("/attention").then((r) => setToday(r.groups)).catch(() => {}); }, [chatId, sheetStamp]);

  useEffect(() => {
    setPanel(null);
    setDrawer(false);
    setError(null);
    stick.current = true;
    if (chatId && shown.current === chatId) return; // this chat was just created here; keep what is on screen
    shown.current = chatId;
    setMessages([]);
    setCurrent(null);
    setFiles([]);
    setHeld([]);
    if (!chatId) { input.current?.focus(); return; }
    api(`/chat/conversations/${chatId}`)
      .then((r) => { if (shown.current === chatId) { setCurrent(r); setMessages(r.messages); } })
      .catch((e) => setError(e.message));
  }, [chatId]);

  useEffect(() => { if (stick.current && thread.current) thread.current.scrollTop = thread.current.scrollHeight; }, [messages, replying]);
  useEffect(() => {
    const box = input.current;
    if (box) { box.style.height = "auto"; box.style.height = `${Math.min(box.scrollHeight, 200)}px`; }
  }, [text]);

  /** The chat is only created when there is something to put in it. */
  async function ensureChat(): Promise<number> {
    if (shown.current) return shown.current;
    const created: Conversation = await api("/chat/conversations", { method: "POST", json: caseRef ? { case_ref: caseRef } : {} });
    shown.current = created.id;
    setCurrent(created);
    navigate(`/assistant/${created.id}`, { replace: true });
    return created.id;
  }

  /** Runs one streamed reply and applies it to the screen, if that chat is still the one showing. */
  async function run(chat: number, path: string, body: unknown, keep: (m: Message[]) => Message[]) {
    setError(null);
    setReplying({ chat, reply: null });
    stick.current = true;
    let reply = 0;
    let written = "";
    const here = () => shown.current === chat;
    const patch = (change: Partial<Message>) => { if (here()) setMessages((all) => all.map((m) => (m.id === reply && m.role === "assistant" ? { ...m, ...change } : m))); };
    try {
      await streamReply(path, body, (event, data) => {
        if (event === "start") {
          reply = data.reply_id;
          setReplying({ chat, reply });
          if (here()) {
            setCurrent(data.conversation);
            setMessages((all) => [...keep(all), data.user_message, {
              id: reply, role: "assistant", content: "", status: "streaming", sources: [], attachments: [], suggestions: [],
              action: null, provider: null, model: null, notice: null, feedback: null,
            }]);
          }
          refresh();
        } else if (event === "context") patch({ sources: data.sources });
        else if (event === "status") patch({ waiting: data.text });
        else if (event === "delta") { written += data.text; patch({ content: written }); }
        else if (event === "reset") { written = ""; patch({ content: "" }); }
        else if (event === "done") { patch({ ...data.message, waiting: undefined }); if (here()) setCurrent(data.conversation); }
      });
    } catch (e) {
      setError((e as Error).message);
      if (here() && reply) patch({ status: "error", notice: "The connection was lost. Reload to see whether the reply was saved." });
      else setText((t) => t || (body as { content?: string })?.content || "");
    }
    setReplying(null);
    refresh();
  }

  async function send(content: string, editOf?: Message) {
    const message = content.trim();
    const attachments = editOf ? editOf.attachments : files;
    if ((!message && !attachments.length) || replying || uploading) return;
    try {
      const chat = await ensureChat();
      if (!editOf) { setText(""); setFiles([]); }
      await run(chat, `/chat/conversations/${chat}/messages`,
        { content: message, attachment_ids: attachments.map((a) => a.id), edit_message_id: editOf?.id ?? null, worksheet_id: sheetId },
        (all) => (editOf ? all.filter((m) => m.id < editOf.id) : all));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function regenerate() {
    if (!chatId || replying) return;
    run(chatId, `/chat/conversations/${chatId}/regenerate`, undefined, (all) => {
      const last = [...all].reverse().find((m) => m.role === "user");
      return all.filter((m) => !last || m.id < last.id);
    });
  }

  const stop = () => { if (replying?.reply) api(`/chat/messages/${replying.reply}/stop`, { method: "POST" }).catch((e) => setError(e.message)); };

  async function upload(chosen: File[], confirmed = attested) {
    if (!chosen.length) return;
    if (!confirmed) { setHeld(chosen); return; }
    const room = 4 - files.length;
    if (chosen.length > room) setError("A message can carry up to 4 files.");
    for (const file of chosen.slice(0, room)) {
      setUploading((n) => n + 1);
      try {
        const chat = await ensureChat();
        const form = new FormData();
        form.append("file", file, file.name || "pasted-image.png");
        form.append("synthetic_attestation", "true");
        const added = await api<Attachment>(`/chat/conversations/${chat}/attachments`, { method: "POST", body: form });
        if (shown.current === chat) setFiles((all) => [...all, added]);
      } catch (e) {
        setError(`${file.name}: ${(e as Error).message}`);
      }
      setUploading((n) => n - 1);
    }
  }

  function confirmSynthetic() {
    setAttested(true);
    try { localStorage.setItem(ATTEST_KEY, "yes"); } catch { /* private window */ }
    const waiting = held;
    setHeld([]);
    upload(waiting, true);
  }

  const onDrop = (e: DragEvent) => { e.preventDefault(); setDragging(false); upload([...e.dataTransfer.files]); };
  const onPaste = (e: ClipboardEvent) => { const pasted = [...e.clipboardData.files]; if (pasted.length) { e.preventDefault(); upload(pasted); } };

  async function change(c: Conversation, body: Partial<Conversation>) {
    try {
      const updated = await api<Conversation>(`/chat/conversations/${c.id}`, { method: "PATCH", json: body });
      if (current?.id === c.id) setCurrent(updated);
      refresh();
    } catch (e) { setError((e as Error).message); }
  }

  async function remove(c: Conversation) {
    if (!window.confirm(`Delete "${c.title}"? This cannot be undone.`)) return;
    try {
      await api(`/chat/conversations/${c.id}`, { method: "DELETE" });
      if (chatId === c.id) navigate("/assistant");
      refresh();
    } catch (e) { setError((e as Error).message); }
  }

  const changed = useCallback((updated: Message) => setMessages((all) => all.map((m) => (m.id === updated.id && m.role === updated.role ? updated : m))), []);
  const cite = useCallback((message: number, n: number) => setPanel({ message, n }), []);
  const showGuide = guide && !panel;

  const busy = replying !== null;
  const panelSources = messages.find((m) => m.id === panel?.message && m.role === "assistant")?.sources ?? [];
  const hour = new Date().getHours();
  const greeting = `Good ${hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"}, ${user.display_name.split(" ")[0]}.`;
  const aboutCase = current?.case_ref ?? caseRef;
  const prompts = aboutCase
    ? [`Why is ${aboutCase} in its current status?`, `What is missing on ${aboutCase}?`, `Summarise ${aboutCase}`, `Draft an email requesting the missing documents for ${aboutCase}`]
    : starters?.prompts ?? [];

  return (
    <div className={`asst${panel || guide ? " with-panel" : ""}${drawer ? " drawer-open" : ""}`}>
      <aside className="side" aria-label="Chats">
        <div className="side-head">
          <span className="wordmark">Underwriting Assistant</span>
          <button type="button" className="icon only-narrow" onClick={() => setDrawer(false)} aria-label="Close chat list"><Icon name="close" /></button>
        </div>
        <button type="button" className="new" onClick={() => { shown.current = -1; navigate("/assistant"); }}><Icon name="plus" />New chat</button>
        <label className="search"><Icon name="search" /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search chats" aria-label="Search chats" /></label>
        <nav className="history">
          {groups(list).map(([name, items]) => (
            <section key={name}>
              <h4>{name}</h4>
              {items.map((c) => (
                <div key={c.id} className={`item${c.id === chatId ? " active" : ""}`}>
                  {renaming?.id === c.id ? (
                    <form onSubmit={(e) => { e.preventDefault(); if (renaming.title.trim()) change(c, { title: renaming.title.trim() }); setRenaming(null); }}>
                      <input autoFocus value={renaming.title} maxLength={120} aria-label="Chat name" onBlur={() => setRenaming(null)}
                        onChange={(e) => setRenaming({ id: c.id, title: e.target.value })} onKeyDown={(e) => e.key === "Escape" && setRenaming(null)} />
                    </form>
                  ) : (
                    <>
                      <Link to={`/assistant/${c.id}`}>{c.title}</Link>
                      <span className="item-tools">
                        <button type="button" aria-label={c.pinned ? "Unpin" : "Pin"} title={c.pinned ? "Unpin" : "Pin"} onClick={() => change(c, { pinned: !c.pinned })}><Icon name="pin" size={14} /></button>
                        <button type="button" aria-label="Rename" title="Rename" onClick={() => setRenaming({ id: c.id, title: c.title })}><Icon name="edit" size={14} /></button>
                        <button type="button" aria-label="Delete" title="Delete" onClick={() => remove(c)}><Icon name="trash" size={14} /></button>
                      </span>
                    </>
                  )}
                </div>
              ))}
            </section>
          ))}
          {!list.length && <p className="empty-list">{search ? "No chats match." : "Your chats will appear here."}</p>}
        </nav>
        <div className="side-foot">
          <Link to="/"><Icon name="back" />Back to workbench</Link>
          <button type="button" onClick={onToggleTheme}><Icon name={theme === "dark" ? "sun" : "moon"} />{theme === "dark" ? "Light" : "Dark"}</button>
          <button type="button" onClick={onNextPalette}><span className="swatch" aria-hidden />Colours: {palette}</button>
          <span>{user.display_name} · {user.role}</span>
        </div>
      </aside>
      <div className="scrim" onClick={() => setDrawer(false)} />

      <main className={`stage${dragging ? " dragging" : ""}`} onDrop={onDrop}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}>
        <header className="top">
          <button type="button" className="icon only-narrow" onClick={() => setDrawer(true)} aria-label="Open chat list"><Icon name="menu" /></button>
          <h1>{current?.title ?? "New chat"}</h1>
          {aboutCase && <Link className="case-chip" to={`/${aboutCase.startsWith("CLM") ? "claims" : "applications"}/${aboutCase}`}>{aboutCase}</Link>}
          <button type="button" className="guide-toggle" aria-pressed={showGuide} onClick={() => { setGuide(!showGuide); setPanel(null); }}>16-step checklist</button>
          {starters && <span className={`mode${starters.mode === "gemini" ? " live" : ""}`}>{starters.mode === "gemini" ? "Gemini" : "Offline mode"}</span>}
        </header>

        <div className="thread" ref={thread} onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}>
          <div className="column">
            {!messages.length && !chatId && (
              <div className="welcome">
                <Aurora />
                <h2>{greeting}</h2>
                <p>{aboutCase ? `Ask anything about ${aboutCase}.` : "Stuck on a step? Ask me and I will walk you through it. No question is too basic."}</p>
                {!aboutCase && today.length > 0 && (
                  <section className="today" aria-label="Needs attention today">
                    <h3>Needs attention today</h3>
                    <div className="today-grid">
                      {today.map((g, i) => (
                        <button type="button" key={g.key} className={`today-card t-${g.tone}`} style={{ animationDelay: `${i * 50}ms` }} onClick={() => send(g.question)}>
                          <strong><CountUp value={g.count} /></strong><span>{g.title}</span><small>{g.lines[0] ?? "Nothing right now"}</small>
                        </button>
                      ))}
                    </div>
                  </section>
                )}
                <div className="starters">{prompts.map((p, i) => <button type="button" key={p} style={{ animationDelay: `${i * 50}ms` }} onClick={() => send(p)}>{p}</button>)}</div>
              </div>
            )}
            {messages.map((m, i) => (
              <MessageView key={`${m.role}-${m.id}`} message={m} last={i === messages.length - 1} busy={busy}
                onCite={cite} onRegenerate={regenerate} onEdit={(original, value) => send(value, original)} onSuggest={(s) => send(s)} onChanged={changed} />
            ))}
          </div>
        </div>

        <div className="composer-wrap">
          <div className="column">
            {error && <div className="alert" role="alert"><span>{error}</span><button type="button" className="icon" onClick={() => setError(null)} aria-label="Dismiss"><Icon name="close" size={14} /></button></div>}
            {held.length > 0 && (
              <div className="attest" role="alertdialog" aria-label="Confirm synthetic files">
                <p><b>Only made-up files.</b> Text is screened and redacted before it reaches Google. Pictures are sent as they are.</p>
                <div><button type="button" onClick={() => setHeld([])}>Cancel</button><button type="button" className="solid" onClick={confirmSynthetic}>These files are synthetic</button></div>
              </div>
            )}
            <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
              {(files.length > 0 || uploading > 0) && (
                <div className="pending">
                  {files.map((a) => (
                    <span key={a.id} className="file-chip">
                      {a.kind === "image" ? <img src={`/api/chat/attachments/${a.id}/image`} alt="" /> : <Icon name="file" />}
                      {a.name}
                      <button type="button" aria-label={`Remove ${a.name}`} onClick={() => setFiles((all) => all.filter((x) => x.id !== a.id))}><Icon name="close" size={12} /></button>
                    </span>
                  ))}
                  {uploading > 0 && <span className="file-chip loading">Reading file…</span>}
                </div>
              )}
              <textarea ref={input} rows={1} value={text} maxLength={8000} placeholder="Ask about any step or case" aria-label="Message"
                onChange={(e) => setText(e.target.value)} onPaste={onPaste}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); } }} />
              <div className="composer-bar">
                <input ref={picker} type="file" multiple hidden accept=".pdf,.docx,.txt,.md,.json,.png,.jpg,.jpeg"
                  onChange={(e) => { upload([...(e.target.files ?? [])]); e.target.value = ""; }} />
                <button type="button" className="icon" onClick={() => picker.current?.click()} aria-label="Attach files" title="Attach files"><Icon name="clip" size={18} /></button>
                <span className="hint">Enter to send · Shift+Enter for a new line</span>
                {busy
                  ? <button type="button" className="go" onClick={stop} aria-label="Stop writing" title="Stop"><Icon name="stop" /></button>
                  : <button type="submit" className="go" disabled={(!text.trim() && !files.length) || uploading > 0} aria-label="Send" title="Send"><Icon name="send" /></button>}
              </div>
            </form>
            <p className="disclaimer">Synthetic demonstration data — not actual USSA policy or underwriting rules. Replies can be wrong; check the sources.</p>
          </div>
        </div>
        {dragging && <div className="drop-hint">Drop files to attach</div>}
      </main>

      {showGuide && (
        <Checklist userKey={user.username} sheetId={sheetId} onSheet={chooseSheet} caseHint={aboutCase} onClose={() => setGuide(false)}
          onChanged={sheetChanged}
          onAsk={(q) => { if (window.innerWidth < 1100) setGuide(false); send(q); }} />
      )}

      {panel && (
        <aside className="sources" aria-label="Sources">
          <header><h3>Sources</h3><button type="button" className="icon" onClick={() => setPanel(null)} aria-label="Close sources"><Icon name="close" /></button></header>
          <div className="source-list">
            {panelSources.map((s) => (
              <section key={s.n} className={s.n === panel.n ? "chosen" : ""} ref={(el) => { if (el && s.n === panel.n) el.scrollIntoView({ block: "nearest" }); }}>
                <div className="source-title"><b>{s.n}</b><div><strong>{s.title}</strong><span>{s.section}{s.cited ? " · cited" : ""}</span></div></div>
                <p>{s.text}</p>
                {s.link && <Link to={s.link}>Open in workbench</Link>}
              </section>
            ))}
          </div>
        </aside>
      )}
    </div>
  );
}
