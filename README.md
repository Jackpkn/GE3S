# GE3S AI Agents Service

Production orchestration service and task-specific AI agents for the **GE3S Platform Suite** (starting with Month 1–2 **GHG Accounting** agents).

## Architecture

- **Orchestration (`orchestration/`):** Central LangGraph `StateGraph` router with deterministic PII scrubbing, schema validation, node-level `RetryPolicy` for transient provider failures, and SQLite audit logging (swappable `RunLogStore` protocol).
- **LLM Layer (`llm/`):** Provider-agnostic async interface supporting **Amazon Bedrock Converse** (`bedrock`) and **Anthropic Claude API** (`anthropic`, native `messages.parse`), plus token cost & Starter/Professional/Enterprise AI credit estimation.
- **GHG Accounting Agents (`agents/ghg/` — Month 1–2):**
  - `ghg.emission_factor_selector`: Pluggable EPA/IEA/IPCC repository lookup + deterministic unit conversion first, with candidate-constrained LLM disambiguation for ambiguous entries.
  - `ghg.report_narrative`: Section-by-section commentary grounded strictly in pre-computed emissions totals, shares, and YoY deltas with automated numeric grounding audit.
- **SDM Agents (`agents/sdm/` — Month 2–3):**
  - `sdm.data_normalisation`: Frontier-LLM semantic header/unit/period mapping paired with deterministic physical unit conversion (`core/units.py`).
  - `sdm.data_validation`: Deterministic missing-field, duplicate, range, unit-policy, and MAD outlier detection enriched with context-specific LLM remediation guidance.
- **ESG Rating Agents (`agents/esg/` — Months 3–6):**
  - `esg.gap_analysis`: Pluggable GRI, SASB, and ESRS disclosure benchmarking with catalog-ID grounding and deterministic framework readiness scoring.
  - `esg.scoring_justification`: Evidence-grounded ESG score rationales with verified `evidence_id` auditing and deterministic weighted roll-ups.
- **Climate Risk Agents (`agents/climate/` — Months 3–5):**
  - `climate.risk_scenario`: IPCC AR6 SSP physical & transition hazard risk mapping per asset and horizon with deterministic portfolio roll-ups.
  - `climate.regulatory_radar`: Monitored regulatory feed screening (EU CBAM, UAE GHG Law, TCFD/IFRS S2, CCTS, CSRD) with live feed injection support.
- **Sustainable Materials Agents (`agents/materials/` — Months 5–8):**
  - `materials.supplier_screening`: Deterministic sustainability threshold pre-screening paired with frontier-LLM risk rationale and due-diligence actions.
  - `materials.substitution_recommender`: Pluggable lower-carbon material catalog recommendations by spend category with deterministic CO2e savings and cost impact math.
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
