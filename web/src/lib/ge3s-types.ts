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
  total_tokens?: number;
  total_ai_credits?: number;
  total_latency_ms?: number;
  warnings?: string[];
}

export type ChatStreamEvent =
  | { event: "status"; data: { message: string } }
  | {
      event: "routing";
      data: {
        mode: "invoke_agent" | "direct_answer" | "clarify";
        agent_name?: string;
        reasoning: string;
      };
    }
  | {
      event: "agent_result";
      data: {
        invoked_agent: string;
        tool_suite: string;
        agent_run: RunEnvelope;
        warnings: string[];
      };
    }
  | { event: "token"; data: { delta: string } }
  | {
      event: "done";
      data: {
        mode: "invoke_agent" | "direct_answer" | "clarify";
        routing_reasoning: string;
        invoked_agent?: string | null;
        tool_suite?: string | null;
        router_tokens: number;
        total_tokens: number;
        total_ai_credits: number;
        total_latency_ms: number;
        warnings: string[];
      };
    }
  | { event: "error"; data: { code?: string; message: string } };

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
