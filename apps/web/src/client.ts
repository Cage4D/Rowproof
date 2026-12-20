import { useEffect, useRef, useState } from "react";
import type { components } from "./api";

export type Schema = components["schemas"];
export type Dataset = Schema["DatasetOut"];
export type Run = Schema["RunOut"];
export type Snapshot = Schema["SnapshotOut"] & { active?: boolean };
export const base = "/api/v1";

export function providerMessage(reason: string | null) {
  switch (reason) {
    case "provider_access_denied":
      return "Fireworks denied access. Check that the server key belongs to an account with Nexus Auto access.";
    case "credentials_rejected":
      return "Fireworks rejected the server key. Check whether it has expired.";
    case "daily_budget_spent":
      return "The server has reached its daily request limit.";
    case "provider_rate_limited":
    case "rate_limited":
      return "Too many requests. Try again later.";
    case "reply_rejected":
      return "The model response failed validation.";
    case "time_budget_spent":
    case "timeout":
      return "Nexus took too long to respond.";
    default:
      return "Nexus is unavailable.";
  }
}

export async function request<T>(path: string, data?: unknown, signal?: AbortSignal): Promise<T> {
  const post = data !== undefined;
  const upload = data instanceof Blob;
  const response = await fetch(base + path, {
    signal,
    method: post ? "POST" : "GET",
    headers: post ? { "Content-Type": upload ? "application/octet-stream" : "application/json" } : {},
    body: upload ? data : JSON.stringify(data),
  });
  if (!response.ok) {
    const { error } = await response.json().catch(() => ({}));
    const details = Array.isArray(error?.details)
      ? error.details.map((row: Record<string, string>) =>
          [row.cell || (row.line ? "Line " + row.line : row.field), row.message].filter(Boolean).join(" — "),
        )
      : [];
    throw new Error([error?.message || `Request failed (${response.status}). Try again.`, ...details].join("\n"));
  }
  return response.json();
}

export function useTask() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function execute(action: (signal: AbortSignal) => Promise<void>) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      await action(controller.signal);
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Please try again.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return { execute, busy, error, setError };
}

// Drafts are memory-only. History and browser storage never contain claim text or rows.
const draftText = new Map<string, string>();
export function saveDraft(id: string, claim: string) {
  if (draftText.size >= 30) draftText.delete(draftText.keys().next().value!);
  draftText.set(id, claim);
}
export const draftFor = (id: string) => draftText.get(id);
export const editContext = new Map<
  string,
  Pick<Run, "normalized_claim" | "plan" | "dataset_id" | "snapshot_id">
>();
export const activeTable = "rowproof.table";
export const viewKey = (id: string) => "rowproof.view." + id;
export function forgetTable(snapshot: string) {
  const keep = recent().filter((item) => {
    if (item.snapshot !== snapshot) return true;
    sessionStorage.removeItem(viewKey(item.id));
    return false;
  });
  draftText.clear();
  editContext.clear();
  sessionStorage.setItem("rowproof.recent", JSON.stringify(keep));
  if (sessionStorage.getItem(activeTable) === snapshot) sessionStorage.removeItem(activeTable);
}
type Recent = { snapshot?: string | null; id: string; dataset: string; created: number };
export function recent(): Recent[] {
  return JSON.parse(sessionStorage.getItem("rowproof.recent") || "[]");
}
export function remember(run: Run) {
  const item = { snapshot: run.snapshot_id, id: run.run_id, dataset: run.dataset_id, created: run.created_at };
  const entries = [item, ...recent().filter((r) => r.id !== item.id)].sort((a, b) => b.created - a.created);
  sessionStorage.setItem("rowproof.recent", JSON.stringify(entries.slice(0, 30)));
}

export function title(data: Dataset) {
  return data.origin === "user_supplied" ? data.title + " (unverified)" : data.title;
}
