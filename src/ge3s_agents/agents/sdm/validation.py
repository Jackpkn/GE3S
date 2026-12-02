"""Agent #3: SDM Data Validation Agent (deterministic detection + LLM remediation)."""

from __future__ import annotations

import json
from dataclasses import asdict

from pydantic import BaseModel, Field

from ge3s_agents.agents.base import AgentExecutionResult, BaseAgent
from ge3s_agents.agents.sdm.checks import RawFinding, detect_findings
from ge3s_agents.agents.sdm.schemas import (
    ValidationIssue,
    ValidationRequest,
    ValidationResponse,
)
from ge3s_agents.llm.base import LLMProvider

_SYSTEM_PROMPT = (
    "You are an enterprise sustainability data quality specialist reviewing pre-reporting KPI "
    "validation findings in GE3S Sustainable Data Management (SDM). "
    "For every finding_id provided, write a concise, domain-specific `explanation` and actionable "
    "`suggested_fix` grounded strictly in the observed values and constraints. "
    "Also write a concise `executive_summary` of overall dataset readiness for GHG/ESG reporting. "
    "Never invent row indices or fabricate findings not present in the input."
)


class _LLMRemediationItem(BaseModel):
    finding_id: int = Field(ge=0)
    explanation: str = Field(min_length=5, max_length=600)
    suggested_fix: str = Field(min_length=5, max_length=600)


class _LLMValidationReview(BaseModel):
    remediations: list[_LLMRemediationItem] = Field(default_factory=list)
    executive_summary: str = Field(min_length=10, max_length=1500)


class DataValidationAgent(BaseAgent[ValidationRequest, ValidationResponse]):
    """Auto-flag missing, duplicate, or out-of-range KPI entries before reporting."""

    name = "sdm.data_validation"
    tool_suite = "SDM"
    description = (
        "Auto-flag missing, duplicate, out-of-range, or anomalous KPI entries before reporting."
    )
    priority = "High"
    phase = "Month 2-3"
    input_model = ValidationRequest
    output_model = ValidationResponse

    async def execute(
        self,
        payload: ValidationRequest,
        llm: LLMProvider,
    ) -> AgentExecutionResult:
        findings = detect_findings(payload)
        flagged_rows = {f.row_index for f in findings}
        blocking_errors = [f for f in findings if f.severity == "error"]

        total = len(payload.records)
        flagged = len(flagged_rows)
        valid = total - flagged
        ready = len(blocking_errors) == 0

        user_prompt = json.dumps(
            {
                "dataset_stats": {
                    "total_records": total,
                    "valid_records": valid,
                    "flagged_records": flagged,
                    "blocking_error_count": len(blocking_errors),
                    "ready_for_reporting": ready,
                },
                "findings": [asdict(f) for f in findings],
                "sample_records": payload.records[:5],
            },
            indent=2,
        )

        llm_res = await llm.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMValidationReview,
            tier="fast",
            max_tokens=1536,
            temperature=0.0,
        )

        review = llm_res.parsed
        rem_by_id = {item.finding_id: item for item in review.remediations}
        issues, warnings = self._merge_findings(findings, rem_by_id)

        response = ValidationResponse(
            total_records=total,
            valid_records=valid,
            flagged_records=flagged,
            ready_for_reporting=ready,
            issues=issues,
            executive_summary=review.executive_summary,
        )
        return AgentExecutionResult(
            output=response.model_dump(),
            usage=llm_res.usage,
            model_id=llm_res.model_id,
            provider=llm_res.provider,
            llm_calls=1,
            warnings=warnings,
        )

    @staticmethod
    def _merge_findings(
        findings: list[RawFinding],
        rem_by_id: dict[int, _LLMRemediationItem],
    ) -> tuple[list[ValidationIssue], list[str]]:
        issues: list[ValidationIssue] = []
        warnings: list[str] = []
        for finding in findings:
            rem = rem_by_id.get(finding.finding_id)
            if rem is None:
                warnings.append(
                    f"LLM omitted remediation for finding_id={finding.finding_id} "
                    f"({finding.issue_type} on row {finding.row_index})."
                )
                explanation = f"{finding.issue_type} on field '{finding.field}'"
                suggested_fix = f"Review constraint {finding.constraint}"
            else:
                explanation = rem.explanation
                suggested_fix = rem.suggested_fix

            issues.append(
                ValidationIssue(
                    row_index=finding.row_index,
                    severity=finding.severity,
                    issue_type=finding.issue_type,
                    field=finding.field,
                    observed_value=finding.observed_value,
                    explanation=explanation,
                    suggested_fix=suggested_fix,
                )
            )
        return issues, warnings
