export type Depth = "quick" | "deep" | "comprehensive";
export type Mode = "auto" | "expand" | "challenge" | "reuse";

export interface Source {
  id: string;
  url: string;
  title: string;
  platform: string;
  platform_name: string;
  published?: string | null;
  access: "full" | "partial" | "snippet" | "metadata" | "restricted" | "unavailable";
  access_label: string;
  provider: string;
  excerpt: string;
  retrieved_at: number;
  score: number;
  community?: string | null;
  engagement?: Record<string, number | null> | null;
  flags: string[];
}

export interface Citation extends Source {
  n: number;
}

export interface Activity {
  kind: string;
  message: string;
  t: number;
  model?: string;
  [k: string]: unknown;
}

export interface Analytics {
  sample_size: number;
  charts_suppressed: boolean;
  min_sample_for_charts: number;
  disclaimer: string;
  platforms: { label: string; count: number }[];
  access: { label: string; count: number }[];
  recency: { by_year: { label: string; count: number }[]; undated: number };
  sentiment: {
    n: number;
    suppressed: boolean;
    method: string;
    counts?: { label: string; count: number }[];
    by_platform?: { platform: string; positive: number; neutral: number; negative: number }[];
  };
  top_terms: { label: string; sources: number }[];
  themes?: { label: string; stance: string; sources: number; summary: string }[];
  themes_method?: string;
  firsthand_sources?: number;
  promotional_sources?: number;
}

export interface Report {
  duration_s: number;
  depth: Depth;
  workflow: string | null;
  stages: string[];
  category: string;
  plan_source: string;
  prompts_used: string[];
  models: { stage: string; model: string; prompt: string; input_tokens: number; output_tokens: number; estimated: boolean; latency_ms: number }[];
  fallbacks: { event: string; stage?: string; from?: string; to?: string; reason?: string; model?: string; wait_s?: number }[];
  ai_requests: { used: number; budget: number };
  tokens: { input: number; output: number; estimated: boolean };
  estimated_charges: string;
  queries: { query: string; platform: string; site?: string | null; provider: string; results: number; ok: boolean; error?: string | null }[];
  platforms: Record<string, { attempted: number; results: number; errors: string[] }>;
  providers: Record<string, { ok: number; errors: Record<string, number> }>;
  candidates_discovered: number;
  duplicates_removed: number;
  homepages_removed: number;
  unsafe_urls_blocked: number;
  sources_analyzed: number;
  retrieval: Record<string, number>;
  limitations: string[];
  notes: string[];
  standing_limitations: string[];
  gap_queries?: string[];
  validation?: Validation | null;
  activity?: Activity[];
}

export interface Validation {
  citations_used: number;
  invalid_ids_removed: string[];
  claims_checked: number;
  weak_support_claims: { sentence: string; ids: string[]; support: number }[];
  snippet_only_claims: number;
  quotes_checked: number;
  quotes_unverified: string[];
  uncited_substantive_sentences: number;
  method: string;
}

export interface AssistantMeta {
  citations?: Citation[];
  followups?: string[];
  validation?: Validation;
  sources?: Source[];
  analytics?: Analytics;
  report?: Report;
  depth?: Depth;
  workflow?: string;
  category?: string;
  export_markdown?: string;
  error?: boolean;
  clarification?: boolean;
  mode?: Mode;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: number;
  run_id?: string | null;
  meta: AssistantMeta;
  // client-only live state
  live?: boolean;
  activity?: Activity[];
  rawStream?: string;
  errorText?: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  pinned: number;
  summary?: string;
}

export interface ResearchOptions {
  depth: Depth;
  platforms_include: string[];
  platforms_exclude: string[];
  time_range: "" | "day" | "week" | "month" | "year";
  geography: string;
  firsthand_only: boolean;
  answer_style: "" | "balanced" | "concise" | "detailed";
}

export interface AppConfig {
  version: string;
  gemini_configured: boolean;
  api_key_masked: string;
  zero_cost_mode: boolean;
  default_depth: Depth;
  search: { searxng: boolean | null; ddgs: boolean; grounding: boolean };
  platforms: { key: string; name: string }[];
  requests_today: number;
  daily_request_budget: number;
}
