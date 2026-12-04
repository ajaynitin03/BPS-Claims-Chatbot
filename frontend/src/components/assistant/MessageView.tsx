import { memo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "../../api";
import { linkCitations, Message } from "./chat";
import { Icon } from "./Icon";

const Markdown = memo(({ text, onCite }: { text: string; onCite: (n: number) => void }) => (
  <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
    a: ({ href, children }) => href?.startsWith("#cite-")
      ? <button type="button" className="cite" onClick={() => onCite(Number(href.slice(6)))} aria-label={`Source ${href.slice(6)}`}>{children}</button>
      : <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>,
    img: ({ alt }) => <span>{alt}</span>, // replies never load remote pictures
    p: ({ children }) => {
      const kids = Array.isArray(children) ? children : [children];
      const first: any = kids[0];
      const text = first?.props?.children;
      const m = first?.type === "strong" && typeof text === "string" ? /^Step (\d+)\s*:?\s*(.*)$/.exec(text) : null;
      return m ? (
        <div className="stepline"><span className="num">{m[1]}</span><p><strong>{m[2] || `Step ${m[1]}`}</strong>{kids.slice(1)}</p></div>
      ) : <p>{children}</p>;
    },
    table: ({ children }) => <div className="md-table"><table>{children}</table></div>,
  }}>{text}</ReactMarkdown>
));

type Props = {
  message: Message; last: boolean; busy: boolean;
  onCite: (messageId: number, n: number) => void; onRegenerate: () => void; onEdit: (m: Message, text: string) => void;
  onSuggest: (text: string) => void; onChanged: (m: Message) => void;
};

function kcBadge(sources: Message["sources"]): string | null {
  const kcs = sources.filter((s) => s.kind === "kc");
  if (!kcs.length) return null;
  const first: any = kcs[0];
  const steps = [...new Set(kcs.map((s: any) => s.step).filter(Boolean))] as number[];
  return `${first.kc_id ?? first.title}${steps.length ? ` · Step${steps.length > 1 ? "s" : ""} ${steps.join(", ")}` : ""}`;
}

function systemsIn(sources: Message["sources"]): string[] {
  const found = new Set<string>();
  for (const s of sources) {
    if (s.kind !== "kc") continue;
    for (const p of (s as any).places ?? []) found.add(String(p.where).split(",")[0].trim());
  }
  return [...found];
}

export default function MessageView({ message: m, last, busy, onCite, onRegenerate, onEdit, onSuggest, onChanged }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [asking, setAsking] = useState(false); // the "what was wrong?" choices after a thumbs-down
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
  async function rate(value: "up" | "down" | null, reason?: string) {
    setAsking(false);
    try {
      onChanged(await api(`/chat/messages/${m.id}`, { method: "PATCH", json: { feedback: value, ...(reason ? { reason } : {}) } }));
    } catch { /* the rating is a nicety; a failed save must not break the chat */ }
  }
  const thumbsDown = () => (m.feedback === "down" ? rate(null) : setAsking((open) => !open));
  return (
    <article className="msg assistant" aria-busy={streaming}>
      <div className="mark" aria-hidden>K</div>
      <div className="body">
        {!streaming && kcBadge(m.sources) && <div className="kc-badge">{kcBadge(m.sources)}</div>}
        {lookups.length > 0 && <div className="lookups">Looked up {lookups.join(" · ")}</div>}
        {streaming && !m.content && <div className="thinking" role="status"><i /><i /><i /><span>{m.waiting ?? "Thinking"}</span></div>}
        {m.content && <div className={`prose${streaming ? " typing" : ""}`}><Markdown text={linkCitations(m.content, m.sources)} onCite={(n) => onCite(m.id, n)} /></div>}
        {!streaming && m.status === "complete" && systemsIn(m.sources).length > 0 && (
          <div className="where-chips" aria-label="Systems to open">
            <span>Open</span>{systemsIn(m.sources).map((n) => <b key={n}>{n}</b>)}
          </div>
        )}
        {m.status === "stopped" && <div className="note">You stopped this reply.</div>}
        {m.status === "error" && <div className="note">{m.notice}</div>}
        {m.notice && m.status !== "error" && <div className="note">{m.notice}</div>}
        {!streaming && (
          <div className="tools">
            <button type="button" title="Copy" onClick={async () => { await navigator.clipboard.writeText(m.content); setCopied(true); setTimeout(() => setCopied(false), 1500); }}><Icon name={copied ? "check" : "copy"} /><span className="sr-only">Copy reply</span></button>
            {last && <button type="button" title="Write again" disabled={busy} onClick={onRegenerate}><Icon name="retry" /><span className="sr-only">Write again</span></button>}
            <button type="button" title="Good reply" aria-pressed={m.feedback === "up"} onClick={() => rate(m.feedback === "up" ? null : "up")}><Icon name="up" /><span className="sr-only">Good reply</span></button>
            <button type="button" title="Poor reply" aria-pressed={m.feedback === "down"} aria-expanded={asking} onClick={thumbsDown}><Icon name="down" /><span className="sr-only">Poor reply</span></button>
            {m.sources.length > 0 && <button type="button" className="sources-link" onClick={() => onCite(m.id, 0)}><Icon name="book" />{cited ? `${cited} cited` : "Sources"}</button>}
            <span className="by">{m.provider === "gemini" ? m.model?.replace("gemini-", "Gemini ").replaceAll("-", " ") : m.provider === "local" ? "Offline answer" : ""}</span>
          </div>
        )}
        {asking && (
          <div className="why-poor" role="group" aria-label="What was wrong with this reply?">
            <span>What was wrong?</span>
            {([["wrong", "Wrong answer"], ["unclear", "Hard to follow"], ["incomplete", "Missing something"], ["not_kc", "Not what the KC says"], ["kc_issue", "Report a KC issue"]] as const).map(([key, label]) =>
              <button type="button" key={key} onClick={() => rate("down", key)}>{label}</button>)}
            <button type="button" className="skip" onClick={() => rate("down")}>Skip</button>
          </div>
        )}
        {last && !streaming && !busy && m.suggestions.length > 0 && (
          <div className="followups">{m.suggestions.map((s) => <button type="button" key={s} onClick={() => onSuggest(s)}>{s}</button>)}</div>
        )}
      </div>
    </article>
  );
}
