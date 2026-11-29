/** Types and the streaming request for the assistant. */
export type Source = { n: number; kind: string; title: string; section: string; text: string; cited?: boolean; link?: string };
export type Attachment = { id: number; name: string; kind: "text" | "image"; size: number };
export type Action = { type: string; application_number: string; applicant: string; items: string[]; done?: boolean };
export type Message = {
  id: number; role: "user" | "assistant"; content: string; status: string; sources: Source[]; attachments: Attachment[];
  suggestions: string[]; action: Action | null; provider: string | null; model: string | null; notice: string | null;
  feedback: "up" | "down" | null; waiting?: string;
};
export type Conversation = { id: number; title: string; pinned: boolean; case_ref: string | null; updated_at: string };

/** POSTs and reads server-sent events until the reply is complete. */
export async function streamReply(path: string, body: unknown, onEvent: (event: string, data: any) => void): Promise<void> {
  const res = await fetch(`/api${path}`, {
    method: "POST", credentials: "same-origin",
    headers: { "X-Requested-With": "copilot", "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok || !res.body) {
    if (res.status === 401) window.dispatchEvent(new Event("signed-out"));
    const detail = await res.json().then((j) => j.detail).catch(() => null);
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = block.match(/^event: (.+)$/m)?.[1];
      const data = block.match(/^data: (.+)$/m)?.[1];
      if (event && data) onEvent(event, JSON.parse(data));
    }
  }
}

/** Turns [2] into a link the renderer shows as a citation chip. Code is left alone. */
export function linkCitations(text: string, sources: Source[]): string {
  const valid = new Set(sources.map((s) => s.n));
  return text.split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/).map((piece, i) =>
    i % 2 ? piece : piece.replace(/\[(\d{1,2})\](?!\()/g, (all, n) => (valid.has(Number(n)) ? `[${n}](#cite-${n})` : all))).join("");
}
