"use client";

const API_KEY =
  typeof window !== "undefined"
    ? window.localStorage.getItem("study_api_key") ?? ""
    : "";

function apiUrl(path: string) {
  return `/api${path}`;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const res = await fetch(apiUrl(path), {
    ...init,
    headers: {
      "X-API-Key": API_KEY,
      ...(init.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...(init.headers ?? {}),
    },
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return (await res.json()) as T;
}
