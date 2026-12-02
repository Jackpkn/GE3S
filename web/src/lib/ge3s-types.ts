export interface HealthStatus {
  status: string;
  version: string;
  environment: string;
  llm_provider: string;
  standard_model: string;
  fast_model: string;
  registered_agents: number;
}

export interface AgentSpec {
  name: string;
  tool_suite: string;
  description: string;
  priority: "High" | "Medium" | "Low";
  phase: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
}

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cache_read_tokens?: number;
  cache_write_tokens?: number;
}

export interface RunTelemetry {
  provider: string;
  model_id: string;
  llm_calls: number;
  usage: TokenUsage;
  cost_usd: number;
  ai_credits: number;
  latency_ms: number;
  pii_redactions: number;
}

export interface RunEnvelope {
  run_id: string;
  agent_name: string;
  tool_suite: string;
  status: "succeeded" | "failed";
  output: Record<string, unknown>;
  warnings: string[];
  telemetry: RunTelemetry;
}

export interface ThreadSummaryRecord {
  session_goal: string;
  verified_facts: string[];
  decisions: string[];
  open_items: string[];
  compacted_message_count: number;
  updated_at: string;
}

export interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
  statusText?: string;
  mode?: "invoke_agent" | "direct_answer" | "clarify";
  routing_reasoning?: string;
  invoked_agent?: string | null;
  tool_suite?: string | null;
  agent_run?: RunEnvelope | null;
  agent_runs?: RunEnvelope[];
  schema_repairs?: number;
  thread_compacted?: boolean;
  total_tokens?: number;
  cache_read_tokens?: number;
  memories_used?: number;
  total_ai_credits?: number;
  total_latency_ms?: number;
  warnings?: string[];
}

export type ChatStreamEvent =
  | { event: "status"; data: { message: string } }
  | {
      event: "thread";
      data: {
        thread_id: string;
        title: string;
        memories_used: number;
        thread_compacted?: boolean;
      };
    }
  | {
      event: "routing";
      data: {
        mode: "invoke_agent" | "direct_answer" | "clarify";
        agent_name?: string;
        planned_agents?: string[];
        reasoning: string;
      };
    }
  | {
      event: "agent_result";
      data: {
        invoked_agent: string;
        tool_suite: string;
        agent_run: RunEnvelope;
        repaired?: boolean;
        warnings: string[];
      };
    }
  | { event: "token"; data: { delta: string } }
  | {
      event: "done";
      data: {
        thread_id?: string | null;
        mode: "invoke_agent" | "direct_answer" | "clarify";
        routing_reasoning: string;
        invoked_agent?: string | null;
        invoked_agents?: string[];
        tool_suite?: string | null;
        schema_repairs?: number;
        thread_compacted?: boolean;
        router_tokens: number;
        total_tokens: number;
        cache_read_tokens?: number;
        cache_write_tokens?: number;
        total_ai_credits: number;
        total_latency_ms: number;
        memories_used?: number;
        prompt_version?: string | null;
        warnings: string[];
      };
    }
  | { event: "error"; data: { code?: string; message: string } };

export interface ChatThreadSummary {
  thread_id: string;
  namespace: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  tool_suites: string[];
  invoked_agents: string[];
  has_summary?: boolean;
}

export interface ThreadMessageRecord {
  message_id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  mode?: "invoke_agent" | "direct_answer" | "clarify" | null;
  routing_reasoning?: string | null;
  invoked_agent?: string | null;
  tool_suite?: string | null;
  agent_run?: RunEnvelope | null;
  agent_runs?: RunEnvelope[];
  schema_repairs?: number;
  total_tokens?: number | null;
  cache_read_tokens?: number | null;
  total_ai_credits?: number | null;
  total_latency_ms?: number | null;
  warnings?: string[];
}

export interface ChatThreadDetail extends ChatThreadSummary {
  summary?: ThreadSummaryRecord | null;
  messages: ThreadMessageRecord[];
}

export type MemoryCategory = "semantic" | "preference" | "episodic";

export interface MemoryRecord {
  memory_id: string;
  namespace: string;
  memory_key: string;
  category: MemoryCategory;
  content: string;
  source_thread_id: string | null;
  source_agent: string | null;
  confidence: number;
  created_at: string;
  updated_at: string;
}

export type WorkspaceSection = "chat" | "workbench" | "pipeline" | "telemetry" | "memory";

export interface ChatApiResponse {
  reply: string;
  mode: "invoke_agent" | "direct_answer" | "clarify";
  routing_reasoning: string;
  invoked_agent: string | null;
  tool_suite: string | null;
  agent_run: RunEnvelope | null;
  router_tokens: number;
  total_tokens: number;
  total_ai_credits: number;
  total_latency_ms: number;
  warnings: string[];
}

export interface PipelineStageSummary {
  stage: string;
  agent_name: string;
  run_id: string;
  tokens: number;
  ai_credits: number;
  latency_ms: number;
}

export interface SDMToGHGPipelineResponse {
  status: "completed" | "blocked_at_validation";
  normalisation: Record<string, unknown>;
  validation: Record<string, unknown>;
  emission_factors: Array<Record<string, unknown>>;
  narrative: Record<string, unknown> | null;
  stages: PipelineStageSummary[];
  total_tokens: number;
  total_ai_credits: number;
  total_latency_ms: number;
}

export interface AgentTokenProfile {
  agent_name: string;
  tool_suite: string;
  recommended_model: string;
  source: "observed" | "baseline";
  observed_runs: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
  est_cost_usd: number;
  est_credits_per_run: number;
}

export interface TierAllocation {
  tier: string;
  monthly_runs_by_agent: Record<string, number>;
  total_monthly_credits: number;
  recommended_credit_allowance: number;
  est_monthly_llm_cost_usd: number;
}

export interface RunAuditRecord {
  run_id: string;
  created_at: string;
  agent_name: string;
  tool_suite: string;
  caller_id: string;
  status: "succeeded" | "failed";
  provider: string;
  model_id: string;
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  ai_credits: number;
  latency_ms: number;
  pii_redactions: number;
  error_code: string | null;
}

export interface CreditEstimatesResponse {
  usd_per_ai_credit: number;
  agent_profiles: AgentTokenProfile[];
  tier_allocations: TierAllocation[];
  observed_telemetry: Array<{
    agent_name: string;
    run_count: number;
    avg_input_tokens: number;
    avg_output_tokens: number;
    avg_cost_usd: number;
    avg_ai_credits: number;
    avg_latency_ms: number;
  }>;
}
