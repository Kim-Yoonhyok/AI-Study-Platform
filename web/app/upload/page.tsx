"use client";

import { useState } from "react";
import { apiFetch } from "../../lib/api";

type Kind = "textbook" | "slides" | "exam";

export default function UploadPage() {
  const [kind, setKind] = useState<Kind>("textbook");
  const [title, setTitle] = useState("");
  const [courseTag, setCourseTag] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [ytUrl, setYtUrl] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submitPdf(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.set("file", file);
      fd.set("kind", kind);
      if (title) fd.set("title", title);
      if (courseTag) fd.set("course_tag", courseTag);
      const data = await apiFetch<{ document_id: string; job_id: string }>(
        "/upload/pdf",
        { method: "POST", body: fd },
      );
      setMsg(`Queued. document=${data.document_id} job=${data.job_id}`);
    } catch (err) {
      setMsg(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitYoutube(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const data = await apiFetch<{ document_id: string; job_id: string }>(
        "/upload/youtube",
        {
          method: "POST",
          body: JSON.stringify({
            url: ytUrl,
            title: title || null,
            course_tag: courseTag || null,
          }),
        },
      );
      setMsg(`Queued. document=${data.document_id} job=${data.job_id}`);
    } catch (err) {
      setMsg(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">Upload material</h1>

      <form onSubmit={submitPdf} className="space-y-3 bg-white p-4 rounded border">
        <h2 className="font-semibold">PDF</h2>
        <div className="flex gap-3">
          <label className="flex-1">
            <div className="text-sm">Kind</div>
            <select
              className="w-full border rounded px-2 py-1"
              value={kind}
              onChange={(e) => setKind(e.target.value as Kind)}
            >
              <option value="textbook">Textbook</option>
              <option value="slides">Slide deck</option>
              <option value="exam">Exam / problem set</option>
            </select>
          </label>
          <label className="flex-1">
            <div className="text-sm">Course tag (optional)</div>
            <input
              className="w-full border rounded px-2 py-1"
              value={courseTag}
              onChange={(e) => setCourseTag(e.target.value)}
            />
          </label>
        </div>
        <label>
          <div className="text-sm">Title (optional)</div>
          <input
            className="w-full border rounded px-2 py-1"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <input
          type="file"
          accept="application/pdf"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <button
          className="px-4 py-2 rounded bg-black text-white disabled:opacity-50"
          disabled={busy || !file}
        >
          Upload PDF
        </button>
      </form>

      <form onSubmit={submitYoutube} className="space-y-3 bg-white p-4 rounded border">
        <h2 className="font-semibold">YouTube link</h2>
        <input
          className="w-full border rounded px-2 py-1"
          placeholder="https://www.youtube.com/watch?v=..."
          value={ytUrl}
          onChange={(e) => setYtUrl(e.target.value)}
        />
        <button
          className="px-4 py-2 rounded bg-black text-white disabled:opacity-50"
          disabled={busy || !ytUrl}
        >
          Ingest video
        </button>
      </form>

      {msg && <pre className="text-sm whitespace-pre-wrap">{msg}</pre>}
    </div>
  );
}
