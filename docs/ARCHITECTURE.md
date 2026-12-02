# GE3S AI Agents Service — Architecture & Handover Brief

## 1. Executive Summary

This service implements the shared AI agent infrastructure and all **10 domain agents across the 5 GE3S Platform Suite tools** outlined in the *GE3S AI Agents Collaboration — Scope of Support* brief, plus a gated multi-agent **SDM → GHG** workflow.

Every agent runs behind a central **LangGraph `StateGraph`** orchestrator with deterministic PII scrubbing, strict Pydantic I/O validation, node-level transient retries, structured JSON logging, SQLite audit persistence (swappable `RunLogStore` protocol), and live-blended AI credit accounting across **Starter, Professional, and Enterprise** client tiers.

---

## 2. Current Environment & Pending Inputs from GE3S

Because the GE3S dev **Anthropic API key**, **anonymised SDM client datasets**, and per-agent **product backlog specification cards** have not yet been provided, the service is built to be **100% plug-and-play** today while remaining immediately ready for GE3S production inputs:

| Pending Input | Current Setup (Live & Verified Today) | Drop-In Switch Once Provided |
|---|---|---|
| **Anthropic API Key** (`Claude API`) | Verified live on **Amazon Bedrock** (`ap-south-1`, `openai.gpt-oss-120b-1:0`) via the provider-agnostic `LLMProvider` layer. | Set `GE3S_LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=<key>` in `.env` (`claude-sonnet-4-6` + `claude-haiku-4-5-20251001` via native `messages.parse`). Zero code changes. |
| **Anonymised SDM Client Datasets** | Evaluated against bundled synthetic anonymised datasets across all 5 tools (`evals/datasets/*.json`). Zero live PII. | Run `uv run python -m ge3s_agents.evals.runner --dataset /path/to/sdm_export.json` to benchmark accuracy, hallucination rate, latency, and real Claude token costs. |
| **Production Reference Catalogs** (EPA/IEA/IPCC, GRI/SASB/ESRS, CBAM/UAE feeds, LCA materials) | Externalised JSON reference seeds behind repository protocols (`EmissionFactorRepository`, `ESGFrameworkRepository`, `RegulatoryFeedRepository`, `MaterialCatalogRepository`). | Override via `GE3S_EF_CATALOG_PATH`, `GE3S_ESG_FRAMEWORK_PATH`, `GE3S_CLIMATE_SCENARIOS_PATH`, `GE3S_REGULATORY_FEED_PATH`, `GE3S_MATERIALS_CATALOG_PATH` — or bind directly to the GE3S SDM data lake. |
| **GE3S AI Conversational Contract** | Decoupled REST endpoints secured via constant-time `X-API-Key` auth (`GET /api/v1/agents` schema discovery + `POST /api/v1/agents/{name}/invoke`). | Align header name or caller claims in `api/deps.py` if GE3S AI uses a custom gateway token format. |

---

## 3. Shared Infrastructure Coverage

1. **Central Agent Orchestration (`orchestration/graph.py`):**
   - LangGraph `StateGraph` (`prepare` → `execute` with `RetryPolicy` on `ProviderTransientError` → `finalize`).
   - Recursive PII scrubbing (`core/security.py`) runs before any payload reaches an external LLM or audit log.
2. **GE3S AI Conversational Integration (`api/v1/`):**
   - Strict separation between the conversational assistant and task-specific agents (`source_layer` tracked per run).
   - Fail-closed startup guard (`core/config.py`) rejects default or missing `GE3S_API_KEYS` in `staging` and `production`.
3. **Evaluation & Testing Suite (`evals/` + `tests/`):**
   - Modular `ScorerRegistry` scoring **accuracy, hallucination rate, avg/p95 latency, tokens, and AI credits** across all 10 agents.
4. **AI Credit Consumption Model (`llm/pricing.py` + `GET /api/v1/credits/estimates`):**
   - Externalised rate and tier configuration (`llm/data/pricing_config.json`, overridable via `GE3S_PRICING_CONFIG_PATH`).
   - Automatically blends live observed run telemetry from `RunLogStore` into Starter, Professional, and Enterprise monthly credit projections (`source: "observed"` vs `"baseline"`).

---

## 4. Implemented Agent Matrix (10 / 10)

| # | Canonical Agent Name | Tool | Priority | Timeline | Grounding / Safety Mechanism |
|---|---|---|---|---|---|
| 1 | `ghg.report_narrative` | GHG Accounting | High | Month 1–2 | Deterministic totals/shares/YoY + numeric grounding audit |
| 2 | `ghg.emission_factor_selector` | GHG Accounting | High | Month 1–2 | Deterministic catalog match first (0 tokens) + catalog-constrained LLM |
| 3 | `sdm.data_validation` | SDM | High | Month 2–3 | Deterministic missing/duplicate/range/MAD checks + LLM remediation |
| 4 | `sdm.data_normalisation` | SDM | High | Month 2–3 | LLM semantic column/unit planning + deterministic `core/units.py` math |
| 5 | `esg.gap_analysis` | ESG Rating | High | Month 3–4 | Authoritative GRI/SASB/ESRS catalog IDs + deterministic readiness % |
| 6 | `climate.risk_scenario` | Climate Risk | Medium | Month 3–5 | Authoritative IPCC AR6 SSP baselines + asset-ID grounding + roll-ups |
| 7 | `climate.regulatory_radar` | Climate Risk | Medium | Month 4–5 | Monitored CBAM/UAE/TCFD feed + runtime `extra_feed_items` injection |
| 8 | `esg.scoring_justification` | ESG Rating | Medium | Month 4–6 | Strict `evidence_id` citation audit + deterministic weighted scores |
| 9 | `materials.supplier_screening` | Sustainable Materials | Medium | Month 5–6 | Deterministic risk/sanction floors that LLM verdicts cannot downgrade |
| 10 | `materials.substitution_recommender` | Sustainable Materials | Low | Month 6–8 | Pluggable LCA material catalog + deterministic tCO2e & USD math |

### Multi-Agent Pipeline (`POST /api/v1/pipelines/sdm-to-ghg`)
Chains `sdm.data_normalisation` → `sdm.data_validation` → *(conditional LangGraph gate)* → `ghg.emission_factor_selector` → `ghg.report_narrative`. If validation detects blocking errors (`ready_for_reporting: false`), the graph short-circuits with `status: "blocked_at_validation"` before any emissions calculation or narrative generation runs.

---

## 5. Deployment & Operations

- **Local Development:** `uv sync && uv run ge3s-agents` (`http://localhost:8000/docs`).
- **Containerised Production:** Multi-stage non-root `Dockerfile` built with `uv sync --locked --no-dev` and built-in `/api/v1/health` `HEALTHCHECK` (`docker compose up --build`).
- **CI Pipeline:** `.github/workflows/ci.yml` runs `ruff check` and `pytest` on every push and pull request.
