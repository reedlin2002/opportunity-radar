// Mirrors the JSON returned by backend/radar/api. Keep in sync with radar/api/serializers.py.

export type Confidence = "high" | "medium" | "low" | "insufficient";

export interface SourceRef {
  key: string;
  name: string;
  region: string;
}

export interface Signal {
  id: number;
  title: string;
  summary: string;
  url: string | null;
  source: SourceRef | null;
  signal_type: string;
  type_label: string;
  published_at: string | null;
  fetched_at: string | null;
  author: string | null;
  region: string;
  language: string | null;
  metrics: Record<string, number>;
  tags: string[];
  topics: string[];
  industries: string[];
  audience: string[];
  pain_categories: { key: string; label: string }[];
  classification: { method: string | null; confidence: number | null; rationale: string[] };
  duplicate_of_id: number | null;
  duplicate_reason: string | null;
  injection_flag: boolean;
  processed: boolean;
  bookmarked: boolean;
  similarity?: number;
  pain_quote?: string | null;
}

export interface SignalDetail extends Signal {
  raw: {
    external_id: string;
    content_hash: string;
    fetched_at: string | null;
    canonical_url: string | null;
    embedding_model: string | null;
    payload: Record<string, unknown>;
  };
  classification_history: {
    method: string;
    model: string | null;
    prompt_version: string | null;
    confidence: number | null;
    result: Record<string, unknown>;
    created_at: string;
  }[];
  entities: { id: number; kind: string; name: string; url: string | null; role: string }[];
  pain_point: {
    statement: string;
    quote: string;
    method: string;
    severity: number;
    cluster: { id: number; title: string; mention_count: number } | null;
  } | null;
  opportunities: { id: number; name: string; kind: string }[];
  duplicates: { id: number; title: string; url: string | null; source: string; reason: string; metrics: Record<string, number> }[];
  similar: Signal[];
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Cluster {
  id: number;
  title: string;
  description: string | null;
  keywords: string[];
  categories: { key: string; label: string }[];
  audience: string[];
  mention_count: number;
  author_count: number;
  source_count: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  weekly_counts: { week: string; count: number }[];
  momentum: number | null;
  label_method: string;
  unsolved: string | null;
  status: string;
  opportunity_id: number | null;
  bookmarked: boolean;
  sample_quote: string | null;
}

export interface ClusterDetail extends Cluster {
  mentions: { pain_point_id: number; statement: string; quote: string; method: string; severity: number; signal: Signal }[];
  existing_solutions: Signal[];
  redirect_to?: number;
}

export interface TracePoint {
  kind: "demand" | "competition" | "feasibility";
  signal_id: number;
  at: string | null;
}

/** Independence of an opportunity's evidence (distinct authors and sources, date span). */
export interface EvidenceSummary {
  demand_mentions: number;
  independent_authors: number;
  independent_sources: number;
  demand_sources: string[];
  competition: number;
  feasibility: number;
  first_evidence_at: string | null;
  last_evidence_at: string | null;
}

export interface OpportunitySummary {
  id: number;
  name: string;
  summary: string;
  problem_statement: string;
  score_total: number | null;
  score_coverage: number;
  evidence_confidence: Confidence;
  evidence_count: number;
  counts: { demand: number; competition: number; feasibility: number };
  workspace_status: string | null;
  validation_status: string;
  narrative_method: string;
  target_audience: string[];
  first_seen_at: string | null;
  last_evidence_at: string | null;
  updated_at: string | null;
  created_at: string | null;
  cluster: { id: number; momentum: number | null; weekly_counts: { week: string; count: number }[]; mention_count: number } | null;
  trace: TracePoint[];
  evidence_summary: EvidenceSummary | null;
  bookmarked: boolean;
  watch_id: number | null;
  note_count?: number;
}

export interface Dimension {
  key: string;
  label: string;
  score: number | null;
  confidence: Confidence;
  rationale: string;
  evidence_ids: number[];
  inputs: Record<string, unknown>;
}

export interface Assessment {
  value: string;
  rationale: string;
  evidence_ids: number[];
  method: string;
  items?: string[];
}

export interface OpportunityDetail extends OpportunitySummary {
  market_demand: string;
  existing_solutions: { signal_id: number; name: string; url: string | null; type: string; source: string; similarity: number | null }[];
  differentiation: string | null;
  technical_feasibility: string | null;
  suggested_technology: string[];
  oss_resources: { signal_id: number; name: string; url: string | null; kind: string; license: string | null; maturity: string | null; similarity: number | null }[];
  business_model: string | null;
  mvp_scope: string[];
  risks: string[];
  assessments: Record<string, Assessment>;
  narrative_updated_at: string | null;
  workspace_added_at: string | null;
  evidence: { id: number; kind: TracePoint["kind"]; similarity: number | null; quote: string | null; added_at: string; signal: Signal }[];
  score: {
    total: number | null;
    coverage: number;
    evidence_confidence: Confidence;
    weights: Record<string, number>;
    dimensions: Dimension[];
    version: string;
    created_at: string;
  } | null;
  score_history: { total: number | null; confidence: Confidence; created_at: string }[];
  history: { id: number; event_type: string; summary: string; data: Record<string, unknown>; created_at: string }[];
  notes: Note[];
}

export interface Note {
  id: number;
  opportunity_id: number;
  kind: "note" | "validation" | "competitor" | "idea";
  title: string;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface Startup {
  id: number;
  name: string;
  website: string | null;
  one_liner: string | null;
  description: string | null;
  founded_year: number | null;
  region: string | null;
  country: string | null;
  industries: string[];
  technologies: string[];
  batch: string | null;
  funding: { stage: string | null; amount_usd: number | null; date: string | null; source_url: string | null } | null;
  business_model: string | null;
  status: string | null;
  source: string;
  source_url: string | null;
  signal_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface Technology {
  id: number;
  name: string;
  kind: "model" | "repository" | "paper";
  summary: string | null;
  url: string | null;
  license: string | null;
  hardware: { params_b?: number; active_params_b?: number; fp16_gb?: number; int4_gb?: number; basis?: string };
  maturity: string;
  categories: string[];
  metrics: Record<string, number>;
  signal_id: number | null;
  first_seen_at: string;
  last_seen_at: string;
  opportunities: { id: number; name: string }[];
}

export interface Job {
  id: number;
  job_type: string;
  source_key: string | null;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  trigger: string;
  attempts: number;
  max_attempts: number;
  run_after: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_s: number | null;
  error: string | null;
  stats: Record<string, unknown>;
  params: Record<string, unknown>;
}

export interface SourcePolicy {
  status: string;
  homepage: string;
  docs_url: string | null;
  auth: string;
  auth_env: string | null;
  rate_limit: string;
  terms: string;
  terms_url: string | null;
  storage: string;
  verified_at: string;
}

export interface Source {
  key: string;
  name: string;
  kind: string;
  region: string;
  enabled: boolean;
  health: string;
  consecutive_failures: number;
  last_success_at: string | null;
  last_error_at: string | null;
  last_error: string | null;
  signals: number;
  config: Record<string, unknown>;
  interval_minutes: number | null;
  next_run_at: string | null;
  last_job: Job | null;
  policy: SourcePolicy | null;
  token_configured: boolean | null;
}

export interface CatalogEntry extends SourcePolicy {
  key: string;
  name: string;
  kind: string;
  region: string;
}

export interface WatchItem {
  id: number;
  kind: string;
  query: string | null;
  target_id: number | null;
  label: string;
  created_at: string;
  last_checked_at: string | null;
  last_alert_at: string | null;
  unread: number;
}

export interface Alert {
  id: number;
  kind: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  read: boolean;
  created_at: string;
  watch: { id: number; kind: string; label: string; target_id: number | null } | null;
}

export interface ReportSummary {
  id: number;
  kind: "daily" | "weekly" | "monthly";
  title: string;
  period_start: string;
  period_end: string;
  generated_by: string;
  trigger: string;
  created_at: string;
  markdown?: string;
}

export interface Overview {
  generated_at: string;
  last_updated: string | null;
  counts: {
    signals_total: number;
    signals_today: number;
    signals_7d: number;
    pain_points_7d: number;
    clusters: number;
    opportunities: number;
    opportunities_updated_7d: number;
    taiwan_7d: number;
  };
  sources: { key: string; name: string; health: string; enabled: boolean; last_success_at: string | null; last_error: string | null }[];
  top_opportunities: OpportunitySummary[];
  new_pain_points: Cluster[];
  startups: Signal[];
  technology: Signal[];
  taiwan: Signal[];
  watch_updates: Alert[];
  trending_topics: { topic: string; last_7d: number; previous_7d: number; change: number }[];
  volume: { day: string; source: string; count: number }[];
}

export interface Health {
  status: string;
  version: string;
  worker: { alive: boolean; last_heartbeat: string | null };
  embedding: { provider: string; detail: string };
  llm: { provider: string; enabled: boolean; method: string };
  fixture_mode: boolean;
}

export interface SettingsView {
  values: {
    llm_provider: string;
    llm_model: string;
    llm_base_url: string;
    ai_daily_budget_usd: number;
    ai_max_calls_per_day: number;
    ai_max_calls_per_run: number;
    ai_price_overrides: Record<string, { input: number; output: number }>;
    scoring_weights: Record<string, number>;
    opportunity_min_mentions: number;
    opportunity_min_authors: number;
    cluster_assign_threshold: number;
    cluster_merge_threshold: number;
    report_timezone: string;
    alert_cooldown_hours: number;
  };
  defaults: SettingsView["values"];
  secrets_configured: Record<string, boolean>;
  providers: { key: string; label: string; needs: string | null }[];
  models: { anthropic: string[]; ollama: string[] };
  default_models: Record<string, string>;
  default_prices: Record<string, { input: number; output: number }>;
  embedding: { provider: string; model: string; detail: string };
  scoring_dimensions: Record<string, string>;
  signal_types: Record<string, string>;
  pain_categories: Record<string, string>;
  schedules: { key: string; job_type: string; source_key: string | null; interval_minutes: number; enabled: boolean; next_run_at: string | null }[];
}

export interface Usage {
  api: { day: string; source: string; requests: number; errors: number; rate_limited: number; last_remaining: number | null }[];
  ai: { day: string; provider: string; model: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number; failed: number }[];
  budget: { calls_24h: number; cost_24h: number; max_calls_per_day: number; daily_budget_usd: number; max_calls_per_run: number };
}

export interface SearchResults {
  query: string;
  signals: { id: number; title: string; type_label: string; source: SourceRef | null }[];
  opportunities: { id: number; name: string; score_total: number | null }[];
  pain_points: Cluster[];
  startups: Startup[];
  technologies: Technology[];
}

/** GET /api/integrations: how AI agents reach this Radar. Reports whether tokens exist, never their values. */
export interface Integrations {
  agent_api: {
    base_path: string;
    version: string;
    read_only: boolean;
    auth: "bearer" | "none";
    token_count: number;
    production_locked: boolean;
    rate_limit_per_minute: number;
    max_page_size: number;
    statement_timeout_ms: number;
    agent_only: boolean;
  };
  tools: { route: string; tool: string; description: string }[];
  skill: { name: string; version: string; path: string };
  env: string;
}

/** Envelope returned by /api/agent/v1/*. */
export interface AgentEnvelope<T> {
  data: T;
  page: { page: number; page_size: number; total: number; has_more: boolean; next_page: number | null } | null;
  meta: {
    api_version: string;
    generated_at: string;
    data_mode: "live" | "fixture";
    last_collected_at: string | null;
    untrusted_content: boolean;
    content_notice: string;
    score_notice: string;
  };
}

export interface AgentStatus {
  sources: { key: string; name: string; origin: string; health: string; stale: boolean; signals: number; last_success_at: string | null }[];
  worker: { alive: boolean; last_heartbeat: string | null };
  analysis: { llm_enabled: boolean; method: "rules" | "llm"; label: string; scoring: string };
  totals: { signals: number; pain_point_clusters: number; opportunities: number };
  freshness: { last_collected_at: string | null; hours_since_collection: number | null; stale_sources: string[]; empty: boolean };
}
