# GE3S AI Agents Service

Production orchestration service and complete **10-agent suite across all 5 tools** of the **GE3S Platform Suite**, plus a gated multi-agent **SDM → GHG** pipeline.

> **Current Provider & Dataset Note:** GE3S dev `ANTHROPIC_API_KEY` and anonymised SDM client datasets have not yet been supplied. The service is verified live on **Amazon Bedrock** with anonymised synthetic benchmark suites and switches to direct **Anthropic Claude** or custom SDM/catalog files via `.env` with zero code changes. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full details.

## Architecture

- **Orchestration (`orchestration/`):** Central LangGraph `StateGraph` router with recursive PII scrubbing, Pydantic validation, node-level `RetryPolicy` for transient failures, SQLite audit logging (swappable `RunLogStore`), and the conditional **SDM → GHG** pipeline (`POST /api/v1/pipelines/sdm-to-ghg`).
- **LLM Layer (`llm/`):** Provider-agnostic async structured outputs supporting **Amazon Bedrock Converse** (`bedrock`) and **Anthropic Claude API** (`anthropic`, native `messages.parse`), plus config-driven, live-blended AI credit projections across Starter, Professional, and Enterprise tiers.
- **Domain Agents (`agents/`):**
  - **GHG Accounting (Months 1–2):** `ghg.emission_factor_selector`, `ghg.report_narrative`
  - **SDM (Months 2–3):** `sdm.data_validation`, `sdm.data_normalisation`
  - **ESG Rating (Months 3–6):** `esg.gap_analysis`, `esg.scoring_justification`
  - **Climate Risk (Months 3–5):** `climate.risk_scenario`, `climate.regulatory_radar`
  - **Sustainable Materials (Months 5–8):** `materials.supplier_screening`, `materials.substitution_recommender`
- **GE3S AI API (`api/v1/`):** Versioned FastAPI endpoints secured by constant-time `X-API-Key` auth (fail-closed in `staging`/`production`), keeping task-specific agents decoupled from the conversational assistant.
- **Evaluation Harness (`evals/`):** Modular `ScorerRegistry` measuring accuracy, hallucination rate, avg/p95 latency, tokens, and AI credits across all 5 tools (`--dataset` CLI overrideable).

## Quickstart

### 1. Start the FastAPI Agent Backend

```bash
cp .env.example .env
# Set AWS_BEARER_TOKEN_BEDROCK (for Bedrock) or ANTHROPIC_API_KEY + GE3S_LLM_PROVIDER=anthropic
uv sync
uv run ge3s-agents
```

Open `http://localhost:8000/docs` (use `X-API-Key: dev-ge3s-local-key` locally) or `http://localhost:8000/api/v1/health`.

### 2. Start the Next.js GE³S AI Console (`web/`)

```bash
cd web
cp .env.example .env.local
pnpm install
pnpm dev
```

Open `http://localhost:3000` to talk directly to **GE³S AI** (conversational layer routing to all 10 task-specific agents), test agents interactively, run the gated **SDM → GHG** pipeline, and inspect live AI credit telemetry.

## Docker

```bash
docker compose up --build
```

## Verification & Evals

```bash
# Lint
uv run ruff check src tests

# Offline deterministic unit & API test suite
uv run pytest -v

# Live evaluation harness across all 5 bundled datasets (or pass --dataset <path>)
uv run python -m ge3s_agents.evals.runner
```
