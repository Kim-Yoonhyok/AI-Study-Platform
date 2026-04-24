"use client";

import { useState } from "react";
import { apiFetch } from "../../lib/api";

type Citation = {
  tag: string;
  doc_id: string;
  chunk_id: string;
  page: number | null;
  start_sec: number | null;
  end_sec: number | null;
  title: string;
  kind: string;
};

type ChatResp = {
  chat_id: string;
  message_id: string;
  content: string;
  citations: Citation[];
};

type Turn = { role: "user" | "assistant"; content: string; citations?: Citation[] };

export default function ChatPage() {
  const [chatId, setChatId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [mode, setMode] = useState<"chat" | "problem_set">("chat");
  const [busy, setBusy] = useState(false);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!input.trim() || busy) return;
    const msg = input.trim();
    setInput("");
    setTurns((t) => [...t, { role: "user", content: msg }]);
    setBusy(true);
    try {
      const resp = await apiFetch<ChatResp>("/chat", {
        method: "POST",
        body: JSON.stringify({ chat_id: chatId, message: msg, mode }),
      });
      setChatId(resp.chat_id);
      setTurns((t) => [
        ...t,
        { role: "assistant", content: resp.content, citations: resp.citations },
      ]);
    } catch (err) {
      setTurns((t) => [...t, { role: "assistant", content: `Error: ${String(err)}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <h1 className="text-2xl font-bold">Chat</h1>
        <label className="text-sm">
          Mode{" "}
          <select
            className="border rounded px-2 py-1"
            value={mode}
            onChange={(e) => setMode(e.target.value as any)}
          >
            <option value="chat">Chat</option>
            <option value="problem_set">Problem set</option>
          </select>
        </label>
      </div>

      <div className="space-y-4">
        {turns.map((t, i) => (
          <div key={i} className={t.role === "user" ? "text-right" : ""}>
            <div
              className={
                "inline-block px-3 py-2 rounded max-w-[90%] whitespace-pre-wrap " +
                (t.role === "user" ? "bg-black text-white" : "bg-white border")
              }
            >
              {t.content}
            </div>
            {t.citations && t.citations.length > 0 && (
              <div className="mt-1 flex gap-1 flex-wrap">
                {t.citations.map((c) => (
                  <span
                    key={c.chunk_id}
                    className="text-xs border rounded px-2 py-0.5 bg-neutral-100"
                    title={`${c.title} · ${c.kind}`}
                  >
                    [{c.tag}] {c.title}
                    {c.page != null ? ` p.${c.page}` : ""}
                    {c.start_sec != null
                      ? ` @${Math.floor(c.start_sec / 60)
                          .toString()
                          .padStart(2, "0")}:${Math.floor(c.start_sec % 60)
                          .toString()
                          .padStart(2, "0")}`
                      : ""}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={send} className="flex gap-2">
        <input
          className="flex-1 border rounded px-3 py-2"
          placeholder="Ask a question about your materials…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button
          className="px-4 py-2 rounded bg-black text-white disabled:opacity-50"
          disabled={busy}
        >
          Send
        </button>
      </form>
    </div>
  );
}
