import type { AppConfig, Conversation, Message, ResearchOptions } from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: { msg: string }) => d.msg).join("; ") : detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  config: () => req<AppConfig>("/api/config"),
  conversations: (q = "") => req<Conversation[]>(`/api/conversations?q=${encodeURIComponent(q)}`),
  conversation: (id: string) => req<{ conversation: Conversation; messages: Message[]; runs: unknown[] }>(`/api/conversations/${id}`),
  patchConversation: (id: string, body: { title?: string; pinned?: boolean }) =>
    req<Conversation>(`/api/conversations/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteConversation: (id: string) => req<{ deleted: boolean }>(`/api/conversations/${id}`, { method: "DELETE" }),
  cancel: (runId: string) => req<{ cancelled: boolean }>(`/api/research/${runId}/cancel`, { method: "POST" }),
  settings: () => req<{ settings: Record<string, unknown>; api_key_masked: string; gemini_configured: boolean }>("/api/settings"),
  saveSettings: (patch: Record<string, unknown>) =>
    req<{ settings: Record<string, unknown> }>("/api/settings", { method: "PUT", body: JSON.stringify(patch) }),
  saveKey: (api_key: string) =>
    req<{ api_key_masked: string; discovery: { ok: boolean; count?: number; error?: string } }>("/api/settings/api-key", {
      method: "PUT",
      body: JSON.stringify({ api_key }),
    }),
  deleteKey: () => req<{ deleted: boolean }>("/api/settings/api-key", { method: "DELETE" }),
  models: () => req<ModelsStatus>("/api/models"),
  refreshModels: () => req<ModelsStatus & { discovery: { ok: boolean; error?: string } }>("/api/models/refresh", { method: "POST" }),
  usage: () => req<UsageSummary>("/api/usage"),
  prompts: () => req<{ prompts: PromptEntry[]; stats: PromptStat[] }>("/api/prompts"),
  providers: () => req<Record<string, unknown>>("/api/providers/health"),
};

export interface ModelRow {
  id: string;
  category: string;
  version: number;
  preview: boolean;
  free_tier: boolean;
  billing_required: boolean;
  available: boolean;
  eligible: boolean;
  source: string;
  input_token_limit: number;
  output_token_limit: number;
  capabilities: string[];
  requests_today: number;
  health: { status: string; cooldown_remaining_s?: number; success_rate?: number | null; avg_latency_ms?: number | null; last_error_kind?: string | null; calls: number };
}
export interface ModelsStatus {
  configured: boolean;
  discovered_at: number | null;
  discovery_error: string | null;
  zero_cost_mode: boolean;
  models: ModelRow[];
  task_preferences: Record<string, string[]>;
}
export interface UsageRow {
  key: string;
  requests: number;
  ok: number;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated: number;
  avg_latency_ms: number | null;
}
export interface UsageSummary {
  quota_day: string;
  today_total: number;
  daily_request_budget: number;
  by_model: UsageRow[];
  by_stage: UsageRow[];
  by_prompt: UsageRow[];
  daily: { day: string; requests: number; input_tokens: number; output_tokens: number; failures: number }[];
  search_today: { key: string; requests: number; ok: number; results: number }[];
  errors_today: { model: string; error_kind: string; n: number }[];
  zero_cost_mode: boolean;
  note: string;
}
export interface PromptEntry {
  id: string;
  version: number;
  kind: string;
  stage: string | null;
  task: string | null;
  purpose: string;
  categories: string[];
  max_input_tokens: number;
  max_output_tokens: number;
  status: string;
  checksum: string;
}
export interface PromptStat {
  prompt_id: string;
  prompt_version: number;
  calls: number;
  ok: number;
  validation_failures: number;
  avg_input: number;
  avg_output: number;
  avg_latency_ms: number;
}

export type StreamEvent = { type: string; [k: string]: unknown };

/** POST /api/research and read the AG-UI style SSE stream. */
export async function streamResearch(
  body: { question: string; conversation_id?: string | null; mode?: string } & Partial<ResearchOptions>,
  onEvent: (e: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const clean: Record<string, unknown> = { ...body };
  if (!clean.time_range) delete clean.time_range;
  if (!clean.answer_style) delete clean.answer_style;
  const res = await fetch("/api/research", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(clean),
    signal,
  });
  if (!res.ok || !res.body) {
    let detail = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") detail = j.detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      for (const line of chunk.split("\n")) {
        if (line.startsWith("data: ")) {
          try {
            onEvent(JSON.parse(line.slice(6)));
          } catch {
            /* ignore malformed line */
          }
        }
      }
    }
  }
}

export function safeStorage(key: string, value?: string): string | null {
  try {
    if (value === undefined) return window.localStorage.getItem(key);
    window.localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
  return null;
}
