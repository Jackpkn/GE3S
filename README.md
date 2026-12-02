# GE3S AI Agents Service

Production orchestration service and task-specific AI agents for the **GE3S Platform Suite** (starting with Month 1–2 **GHG Accounting** agents).

## Architecture

- **Orchestration (`orchestration/`):** Central LangGraph `StateGraph` router with deterministic PII scrubbing, schema validation, node-level `RetryPolicy` for transient provider failures, and SQLite audit logging (swappable `RunLogStore` protocol).
- **LLM Layer (`llm/`):** Provider-agnostic async interface supporting **Amazon Bedrock Converse** (`bedrock`) and **Anthropic Claude API** (`anthropic`, native `messages.parse`), plus token cost & Starter/Professional/Enterprise AI credit estimation.
- **GHG Accounting Agents (`agents/ghg/`):**
  - `ghg.emission_factor_selector`: Deterministic EPA/IEA/IPCC lookup + unit conversion first, with candidate-constrained LLM disambiguation for ambiguous entries.
  - `ghg.report_narrative`: Section-by-section commentary grounded strictly in pre-computed emissions totals, shares, and YoY deltas with automated numeric grounding audit.
- **GE3S AI API (`api/v1/`):** Versioned FastAPI endpoints authenticated via constant-time `X-API-Key` verification, keeping task agents decoupled from the conversational layer.
- **Evaluation Harness (`evals/`):** Automated accuracy, hallucination rate, latency (avg/p95), and token/credit benchmarking against anonymised datasets.

## Quickstart

```bash
cp .env.example .env
# Set AWS_BEARER_TOKEN_BEDROCK (for Bedrock) or ANTHROPIC_API_KEY (for Anthropic)
uv sync
uv run ge3s-agents
```

## Verification & Evals

```bash
# Lint
uv run ruff check src tests

# Unit & API tests (deterministic, offline)
uv run pytest -v

# Run GHG evaluation harness against active provider in .env
uv run python -m ge3s_agents.evals.runner
```
