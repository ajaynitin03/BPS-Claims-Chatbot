import { memo, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "../../api";
import { Action, linkCitations, Message } from "./chat";
import { Icon } from "./Icon";

const Markdown = memo(({ text, onCite }: { text: string; onCite: (n: number) => void }) => (
  <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
    a: ({ href, children }) => href?.startsWith("#cite-")
      ? <button type="button" className="cite" onClick={() => onCite(Number(href.slice(6)))} aria-label={`Source ${href.slice(6)}`}>{children}</button>
      : <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>,
    img: ({ alt }) => <span>{alt}</span>, // replies never load remote pictures
    table: ({ children }) => <div className="md-table"><table>{children}</table></div>,
  }}>{text}</ReactMarkdown>
));

function ActionCard({ action, messageId, onChanged }: { action: Action; messageId: number; onChanged: (m: Message) => void }) {
  const [state, setState] = useState<"idle" | "busy" | "hidden">("idle");
  const [error, setError] = useState<string | null>(null);
  if (state === "hidden") return null;
  async function confirm() {
    setState("busy");
    setError(null);
    try {
      await api(`/applications/${action.application_number}/review`, { method: "POST", json: { action: "request_information", reason_code: "R07", comment: "Requested from the assistant" } });
      onChanged(await api(`/chat/messages/${messageId}`, { method: "PATCH", json: { action_done: true } }));
    } catch (e) {
      setError((e as Error).message);
    }
    setState("idle");
  }
  return (
    <div className="action-card">
      <b>{action.done ? "Evidence request recorded" : "Record an evidence request?"}</b>
      <span>{action.application_number} · {action.applicant}</span>
      <ul>{action.items.map((item) => <li key={item}>{item}</li>)}</ul>
      {action.done
        ? <Link to={`/applications/${action.application_number}`}>Open the application</Link>
        : <div className="action-buttons">
            <button type="button" className="solid" disabled={state === "busy"} onClick={confirm}>{state === "busy" ? "Recording…" : "Confirm request"}</button>
            <button type="button" onClick={() => setState("hidden")}>Not now</button>
          </div>}
      {!action.done && <small>Nothing is sent to anyone. The request is recorded on the case with a due date.</small>}
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}

type Props = {
  message: Message; last: boolean; busy: boolean;
  onCite: (messageId: number, n: number) => void; onRegenerate: () => void; onEdit: (m: Message, text: string) => void;
  onSuggest: (text: string) => void; onChanged: (m: Message) => void;
};

export default function MessageView({ message: m, last, busy, onCite, onRegenerate, onEdit, onSuggest, onChanged }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const files = m.attachments.length > 0 && (
    <div className="files">
      {m.attachments.map((a) => a.kind === "image"
        ? <img key={a.id} src={`/api/chat/attachments/${a.id}/image`} alt={a.name} />
        : <span key={a.id} className="file-chip"><Icon name="file" />{a.name}</span>)}
    </div>
  );

  if (m.role === "user") {
    return (
      <article className="msg user">
        {files}
        {draft === null ? (
          <>
            {m.content && <div className="bubble">{m.content}</div>}
            <div className="tools">
              <button type="button" disabled={busy} onClick={() => setDraft(m.content)} title="Edit and resend"><Icon name="edit" /><span className="sr-only">Edit and resend</span></button>
            </div>
          </>
        ) : (
          <form className="editor" onSubmit={(e) => { e.preventDefault(); onEdit(m, draft.trim()); setDraft(null); }}>
            <textarea autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Edit your message" />
            <div><button type="button" onClick={() => setDraft(null)}>Cancel</button><button type="submit" className="solid" disabled={!draft.trim()}>Send again</button></div>
          </form>
        )}
      </article>
    );
  }

  const streaming = m.status === "streaming";
  const lookups = [...new Set(m.sources.filter((s) => s.kind === "case" || s.kind === "lookup").map((s) => s.title))];
  const cited = m.sources.filter((s) => s.cited).length;
  async function rate(value: "up" | "down") {
    onChanged(await api(`/chat/messages/${m.id}`, { method: "PATCH", json: { feedback: m.feedback === value ? null : value } }));
  }
  return (
    <article className="msg assistant" aria-busy={streaming}>
      <div className="mark" aria-hidden>U</div>
      <div className="body">
        {lookups.length > 0 && <div className="lookups">Looked up {lookups.join(" · ")}</div>}
        {streaming && !m.content && <div className="thinking" role="status"><i /><i /><i /><span>{m.waiting ?? "Thinking"}</span></div>}
        {m.content && <div className={`prose${streaming ? " typing" : ""}`}><Markdown text={linkCitations(m.content, m.sources)} onCite={(n) => onCite(m.id, n)} /></div>}
        {m.status === "stopped" && <div className="note">You stopped this reply.</div>}
        {m.status === "error" && <div className="note">{m.notice}</div>}
        {m.notice && m.status !== "error" && <div className="note">{m.notice}</div>}
        {!streaming && m.action && <ActionCard action={m.action} messageId={m.id} onChanged={onChanged} />}
        {!streaming && (
          <div className="tools">
            <button type="button" title="Copy" onClick={async () => { await navigator.clipboard.writeText(m.content); setCopied(true); setTimeout(() => setCopied(false), 1500); }}><Icon name={copied ? "check" : "copy"} /><span className="sr-only">Copy reply</span></button>
            {last && <button type="button" title="Write again" disabled={busy} onClick={onRegenerate}><Icon name="retry" /><span className="sr-only">Write again</span></button>}
            <button type="button" title="Good reply" aria-pressed={m.feedback === "up"} onClick={() => rate("up")}><Icon name="up" /><span className="sr-only">Good reply</span></button>
            <button type="button" title="Poor reply" aria-pressed={m.feedback === "down"} onClick={() => rate("down")}><Icon name="down" /><span className="sr-only">Poor reply</span></button>
            {m.sources.length > 0 && <button type="button" className="sources-link" onClick={() => onCite(m.id, 0)}><Icon name="book" />{cited ? `${cited} cited` : "Sources"}</button>}
            <span className="by">{m.provider === "gemini" ? m.model?.replace("gemini-", "Gemini ").replaceAll("-", " ") : m.provider === "local" ? "Offline answer" : ""}</span>
          </div>
        )}
        {last && !streaming && !busy && m.suggestions.length > 0 && (
          <div className="followups">{m.suggestions.map((s) => <button type="button" key={s} onClick={() => onSuggest(s)}>{s}</button>)}</div>
        )}
      </div>
    </article>
  );
}
