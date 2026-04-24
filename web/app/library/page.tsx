"use client";

import useSWR from "swr";
import { apiFetch } from "../../lib/api";

type Doc = {
  id: string;
  kind: string;
  title: string;
  course_tag: string | null;
  status: string;
  created_at: string;
};

export default function LibraryPage() {
  const { data, error, isLoading, mutate } = useSWR<Doc[]>("/library", (p: string) =>
    apiFetch<Doc[]>(p),
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Library</h1>
        <button className="px-3 py-1 border rounded" onClick={() => mutate()}>
          Refresh
        </button>
      </div>
      {isLoading && <p>Loading…</p>}
      {error && <p className="text-red-600">{String(error)}</p>}
      <table className="w-full text-sm">
        <thead className="text-left border-b">
          <tr>
            <th className="py-2">Title</th>
            <th>Kind</th>
            <th>Course</th>
            <th>Status</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {(data ?? []).map((d) => (
            <tr key={d.id} className="border-b">
              <td className="py-2">{d.title}</td>
              <td>{d.kind}</td>
              <td>{d.course_tag ?? "—"}</td>
              <td>{d.status}</td>
              <td>{new Date(d.created_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
