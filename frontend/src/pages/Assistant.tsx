import { ClipboardEvent, DragEvent, useCallback, useEffect, useRef, useState } from "react";
import StepWalker from "../components/StepWalker";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { Attachment, Conversation, Message, streamReply } from "../components/assistant/chat";
import { Icon } from "../components/assistant/Icon";
import MessageView from "../components/assistant/MessageView";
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

type Lock = { locked: boolean; message: string; test: { ref: string } | null };

export default function Assistant({ user }: { user: any }) {
  const location = useLocation();
  const navigate = useNavigate();
  const chatId = Number(location.pathname.split("/")[2]) || null;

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
  const [starters, setStarters] = useState<{ prompts: { group: string; text: string }[]; mode: string; model: string } | null>(null);
  const [renaming, setRenaming] = useState<{ id: number; title: string } | null>(null);
  const [lock, setLock] = useState<Lock | null>(null);
  const [walking, setWalking] = useState(false);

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
  // A Test switches the assistant off. Look again whenever the person comes back to this tab.
  useEffect(() => {
    const look = () => api<Lock>("/chat/status").then(setLock).catch(() => {});
    look();
    window.addEventListener("focus", look);
    return () => window.removeEventListener("focus", look);
  }, []);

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
    const created: Conversation = await api("/chat/conversations", { method: "POST", json: {} });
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
              provider: null, model: null, notice: null, feedback: null,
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
      api<Lock>("/chat/status").then(setLock).catch(() => {}); // a refused reply usually means a Test started elsewhere
      if (here() && reply) patch({ status: "error", notice: "The connection was lost. Reload to see whether the reply was saved." });
      else setText((t) => t || (body as { content?: string })?.content || "");
    }
    setReplying(null);
    refresh();
  }

  async function send(content: string, editOf?: Message) {
    const message = content.trim();
    const attachments = editOf ? editOf.attachments : files;
    if ((!message && !attachments.length) || replying || uploading || lock?.locked) return;
    try {
      const chat = await ensureChat();
      if (!editOf) { setText(""); setFiles([]); }
      await run(chat, `/chat/conversations/${chat}/messages`,
        { content: message, attachment_ids: attachments.map((a) => a.id), edit_message_id: editOf?.id ?? null },
        (all) => (editOf ? all.filter((m) => m.id < editOf.id) : all));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function regenerate() {
    if (!chatId || replying || lock?.locked) return;
    run(chatId, `/chat/conversations/${chatId}/regenerate`, undefined, (all) => {
      const last = [...all].reverse().find((m) => m.role === "user");
      return all.filter((m) => !last || m.id < last.id);
    });
  }

  const stop = () => { if (replying?.reply) api(`/chat/messages/${replying.reply}/stop`, { method: "POST" }).catch((e) => setError(e.message)); };

  async function upload(chosen: File[], confirmed = attested) {
    if (!chosen.length || lock?.locked) return;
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

  const busy = replying !== null;
  const panelSources = messages.find((m) => m.id === panel?.message && m.role === "assistant")?.sources ?? [];
  const prompts = starters?.prompts ?? [];

  return (
    <div className={`asst${panel ? " with-panel" : ""}${drawer ? " drawer-open" : ""}`}>
      <aside className="side" aria-label="Chats">
        <div className="side-head">
          <span className="wordmark">Chats</span>
          <button type="button" className="icon only-narrow" onClick={() => setDrawer(false)} aria-label="Close chat list"><Icon name="close" /></button>
        </div>
        <button type="button" className="new" disabled={!!lock?.locked} onClick={() => { shown.current = -1; navigate("/assistant"); }}><Icon name="plus" />New chat</button>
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
        <div className="side-foot"><span>{starters ? (starters.mode === "gemini" ? "Answers written with Gemini" : "Offline mode: answers are quoted from the KC") : ""}</span></div>
      </aside>
      <div className="scrim" onClick={() => setDrawer(false)} />

      <main className={`chat-stage${dragging ? " dragging" : ""}`} onDrop={onDrop}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}>
        <header className="top">
          <button type="button" className="icon only-narrow" onClick={() => setDrawer(true)} aria-label="Open chat list"><Icon name="menu" /></button>
          <h1>{current?.title ?? "New chat"}</h1>
        </header>

        <div className="thread" ref={thread} onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}>
          <div className="column">
            {!messages.length && !chatId && (
              <div className="welcome">
                <div className="welcome-mark" aria-hidden>K</div>
                <h2>KC Assistant</h2>
                <p>Ask how to do a step, where to click, or what to do when something does not match. Answers come only from the Knowledge Center and tell you which system and page to open.</p>
                <ul className="scope" aria-label="What I can help with">
                  <li>Knowledge Center procedures</li><li>Claims</li><li>Quotes</li>
                </ul>
                <div className="starters">
                  {prompts.map((p) => (
                    <button type="button" key={p.text} disabled={!!lock?.locked} onClick={() => send(p.text)}>
                      <small>{p.group}</small>{p.text}
                    </button>
                  ))}
                </div>
                <p className="fine">Not sure of the wording? Type it your own way. If the KC does not cover it, I will say so and your question is passed to a supervisor.</p>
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
            {lock?.locked && (
              <div className="locked" role="status">
                <b>The assistant is switched off during your Test.</b>
                <span>It comes back as soon as you finish the test.</span>
                {lock.test && <Link className="button primary" to={`/simulator/${lock.test.ref}`}>Return to the test</Link>}
              </div>
            )}
            {walking && !lock?.locked && <StepWalker disabled={!!replying} onClose={() => setWalking(false)} onAsk={(t) => send(t)} />}
            <form className={`composer${lock?.locked ? " off" : ""}`} onSubmit={(e) => { e.preventDefault(); send(text); }}>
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
              <textarea ref={input} rows={1} value={text} maxLength={8000} disabled={!!lock?.locked} placeholder="Ask about any step in a KC" aria-label="Message"
                onChange={(e) => setText(e.target.value)} onPaste={onPaste}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); } }} />
              <div className="composer-bar">
                <input ref={picker} type="file" multiple hidden accept=".pdf,.docx,.txt,.md,.json,.png,.jpg,.jpeg"
                  onChange={(e) => { upload([...(e.target.files ?? [])]); e.target.value = ""; }} />
                <button type="button" className="icon" disabled={!!lock?.locked} onClick={() => picker.current?.click()} aria-label="Attach files" title="Attach files"><Icon name="clip" size={18} /></button>
                <button type="button" className={`steps-toggle${walking ? " on" : ""}`} disabled={!!lock?.locked} aria-pressed={walking} onClick={() => setWalking(!walking)} title="Follow a KC step by step">I'm on a step</button>
                <span className="hint">Enter to send · Shift+Enter for a new line</span>
                {busy
                  ? <button type="button" className="go" onClick={stop} aria-label="Stop writing" title="Stop"><Icon name="stop" /></button>
                  : <button type="submit" className="go" disabled={(!text.trim() && !files.length) || uploading > 0 || !!lock?.locked} aria-label="Send" title="Send"><Icon name="send" /></button>}
              </div>
            </form>
            <p className="disclaimer">Replies can be wrong. Check the KC step before you act on one.</p>
          </div>
        </div>
        {dragging && !lock?.locked && <div className="drop-hint">Drop files to attach</div>}
      </main>

      {panel && (
        <aside className="sources" aria-label="Sources">
          <header><h3>Sources</h3><button type="button" className="icon" onClick={() => setPanel(null)} aria-label="Close sources"><Icon name="close" /></button></header>
          <div className="source-list">
            {panelSources.map((s) => (
              <section key={s.n} className={s.n === panel.n ? "chosen" : ""} ref={(el) => { if (el && s.n === panel.n) el.scrollIntoView({ block: "nearest" }); }}>
                <div className="source-title"><b>{s.n}</b><div><strong>{s.title}</strong><span>{s.section}{s.cited ? " · cited" : ""}</span></div></div>
                <p>{s.text}</p>
                {s.link && <Link to={s.link}>Open in the knowledge library</Link>}
              </section>
            ))}
          </div>
        </aside>
      )}
    </div>
  );
}
