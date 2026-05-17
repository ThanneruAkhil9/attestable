"""
Tribunal — Deterministic Adjudicator
=====================================
Takes the Prosecutor's findings and the Defender's findings, and produces a
final verdict using a deterministic rubric (NOT another LLM call).

Why deterministic? Three reasons:
  1. Auditability: every Tribunal decision is reproducible from the inputs.
     Regulators can replay any verdict.
  2. No compounding hallucination: a third LLM as judge could confidently
     overrule both agents on a hallucinated basis.
  3. Insurability: insurers can underwrite this layer because the rules are
     written down.

Rubric:
  - If Prosecutor verdict = "deficient" AND has at least one high-severity
    finding → DEFICIENT (high confidence)
  - If both agree → that verdict (high confidence)
  - If disagree → ESCALATE_TO_HUMAN (the system flags for analyst review,
    presenting both arguments side-by-side)
  - If both "inconclusive" → INCONCLUSIVE — recommend expanded sample
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from src.agents.prosecutor import ProsecutorResult
from src.agents.defender import DefenderResult


class TribunalVerdict(BaseModel):
    """The final verdict from the Tribunal."""
    control_id: str
    verdict: str = Field(..., description="effective | deficient | escalate_to_human | inconclusive")
    severity: str = Field(..., description="none | deficiency | significant_deficiency | material_weakness")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    prosecutor_verdict: str
    defender_verdict: str
    agreement: bool
    high_severity_findings_count: int
    medium_severity_findings_count: int
    requires_human_review: bool
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


# ---- PCAOB-aligned severity classification ----
# - Deficiency: control failure that doesn't meaningfully impact financial reporting
# - Significant Deficiency: less severe than material weakness, but important enough
#                          to merit attention by audit committee
# - Material Weakness: reasonable possibility of material misstatement that would not
#                     be prevented or detected
#
# Our rubric maps finding severity + count to these categories.
def classify_severity(high_count: int, medium_count: int, low_count: int) -> str:
    """Map finding counts to PCAOB-aligned severity."""
    if high_count >= 2 or (high_count >= 1 and medium_count >= 3):
        return "material_weakness"
    if high_count >= 1 or medium_count >= 2:
        return "significant_deficiency"
    if medium_count >= 1 or low_count >= 3:
        return "deficiency"
    return "none"


class Tribunal:
    """Deterministic adjudicator between Prosecutor and Defender."""

    @staticmethod
    def adjudicate(
        prosecutor: ProsecutorResult,
        defender: DefenderResult,
    ) -> TribunalVerdict:
        """Apply the rubric and produce a final verdict."""
        # Count findings by severity (only Prosecutor produces severity)
        high = sum(1 for f in prosecutor.findings if f.severity == "high")
        medium = sum(1 for f in prosecutor.findings if f.severity == "medium")
        low = sum(1 for f in prosecutor.findings if f.severity == "low")

        # Decide verdict based on rubric
        p_verdict = prosecutor.overall_verdict
        d_verdict = defender.overall_verdict
        agreement = (p_verdict == d_verdict)

        # Rule 1: Prosecutor flags deficient + has high-severity findings → deficient
        if p_verdict == "deficient" and high >= 1:
            severity = classify_severity(high, medium, low)
            return TribunalVerdict(
                control_id=prosecutor.control_id,
                verdict="deficient",
                severity=severity,
                confidence=min(0.95, prosecutor.confidence + 0.1),
                reasoning=(
                    f"Prosecutor identified {high} high-severity finding(s). "
                    f"Per Tribunal rubric, any high-severity exception in evidence "
                    f"sample drives a {severity.replace('_', ' ')} classification. "
                    f"Prosecutor rationale: {prosecutor.reasoning}"
                ),
                prosecutor_verdict=p_verdict,
                defender_verdict=d_verdict,
                agreement=agreement,
                high_severity_findings_count=high,
                medium_severity_findings_count=medium,
                requires_human_review=(severity == "material_weakness"),  # MW always requires human
            )

        # Rule 2: Both agree → take that verdict
        if agreement:
            avg_confidence = (prosecutor.confidence + defender.confidence) / 2
            severity = classify_severity(high, medium, low) if p_verdict == "deficient" else "none"
            return TribunalVerdict(
                control_id=prosecutor.control_id,
                verdict=p_verdict,
                severity=severity,
                confidence=avg_confidence,
                reasoning=(
                    f"Both agents agree: {p_verdict}. "
                    f"Prosecutor confidence: {prosecutor.confidence:.2f}; "
                    f"Defender confidence: {defender.confidence:.2f}. "
                    f"Agreement raises Tribunal confidence to {avg_confidence:.2f}."
                ),
                prosecutor_verdict=p_verdict,
                defender_verdict=d_verdict,
                agreement=True,
                high_severity_findings_count=high,
                medium_severity_findings_count=medium,
                requires_human_review=(severity in ("material_weakness", "significant_deficiency")),
            )

        # Rule 3: Disagree → escalate to human
        return TribunalVerdict(
            control_id=prosecutor.control_id,
            verdict="escalate_to_human",
            severity=classify_severity(high, medium, low),
            confidence=0.5,
            reasoning=(
                f"Agents DISAGREE — Prosecutor: {p_verdict} (conf {prosecutor.confidence:.2f}); "
                f"Defender: {d_verdict} (conf {defender.confidence:.2f}). "
                f"Per Tribunal rubric, disagreement requires human analyst adjudication. "
                f"Both arguments and evidence presented for review."
            ),
            prosecutor_verdict=p_verdict,
            defender_verdict=d_verdict,
            agreement=False,
            high_severity_findings_count=high,
            medium_severity_findings_count=medium,
            requires_human_review=True,
        )
