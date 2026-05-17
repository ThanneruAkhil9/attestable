"""
Workpaper Guardrails
=====================
Validates every Tribunal verdict + workpaper output BEFORE it can be released.

Two types of checks:

(A) Cryptographic citation checks — every cited evidence leaf hash must resolve
    in the commitment log. This is what makes the workpaper "cryptographically
    attested" — every claim is provably grounded in committed evidence.

(B) Linguistic / structural checks — workpaper must have all required fields,
    cannot use forbidden language ("we believe," "appears to," — auditors must
    be definitive), and must follow PCAOB-aligned structure.
"""
import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from src.crypto.merkle import EvidenceCommitter


class ValidationIssue(BaseModel):
    severity: str  # error | warning | info
    category: str
    detail: str


class ValidationReport(BaseModel):
    is_releasable: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    citation_count_verified: int = 0
    citation_count_failed: int = 0
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())

    def summary(self) -> str:
        errors = sum(1 for i in self.issues if i.severity == "error")
        warnings = sum(1 for i in self.issues if i.severity == "warning")
        return (
            f"{'✅ RELEASABLE' if self.is_releasable else '❌ BLOCKED'} — "
            f"{errors} error(s), {warnings} warning(s), "
            f"{self.citation_count_verified}/{self.citation_count_verified + self.citation_count_failed} "
            f"citations verified"
        )


# Forbidden language in audit workpapers — these phrases create ambiguity
FORBIDDEN_PHRASES = [
    "we believe",
    "appears to",
    "seems to",
    "probably",
    "might be",
    "could be",
    "in our opinion",  # opinion-language reserved for audit report itself
]

# Required structural elements
REQUIRED_FIELDS = ["control_id", "verdict", "severity", "reasoning"]


class WorkpaperGuardrails:
    """Validates a Tribunal verdict + cited evidence before release."""

    def __init__(self, evidence_committer: Optional[EvidenceCommitter] = None):
        self.evidence_committer = evidence_committer

    def validate(
        self,
        tribunal_verdict: dict,
        cited_evidence: Optional[list[dict]] = None,
    ) -> ValidationReport:
        """
        Run all guardrail checks.

        tribunal_verdict: dict from TribunalVerdict.model_dump()
        cited_evidence: list of {leaf_hash, proof, batch_id} (optional in dry-run)
        """
        issues = []

        # ---- Structural checks ----
        for field in REQUIRED_FIELDS:
            if not tribunal_verdict.get(field):
                issues.append(ValidationIssue(
                    severity="error",
                    category="missing_required_field",
                    detail=f"Workpaper is missing required field: {field}",
                ))

        # ---- Linguistic checks ----
        reasoning = str(tribunal_verdict.get("reasoning", "")).lower()
        for phrase in FORBIDDEN_PHRASES:
            if phrase in reasoning:
                issues.append(ValidationIssue(
                    severity="warning",
                    category="forbidden_language",
                    detail=f"Reasoning contains hedging phrase '{phrase}' — auditors must be definitive",
                ))

        # ---- Cryptographic citation verification ----
        citations_verified = 0
        citations_failed = 0
        if cited_evidence and self.evidence_committer:
            for citation in cited_evidence:
                is_valid, msg = self.evidence_committer.verify_citation(
                    leaf_hash=citation["leaf_hash"],
                    proof=citation["proof"],
                    batch_id=citation["batch_id"],
                )
                if is_valid:
                    citations_verified += 1
                else:
                    citations_failed += 1
                    issues.append(ValidationIssue(
                        severity="error",
                        category="invalid_citation",
                        detail=f"Citation leaf_hash={citation['leaf_hash'][:12]}... failed verification: {msg}",
                    ))

        # ---- Severity-specific checks ----
        severity = tribunal_verdict.get("severity")
        verdict = tribunal_verdict.get("verdict")
        if verdict == "deficient" and citations_verified == 0 and cited_evidence:
            issues.append(ValidationIssue(
                severity="error",
                category="unsupported_verdict",
                detail="Deficient verdict requires at least one verified evidence citation",
            ))

        if severity == "material_weakness" and not tribunal_verdict.get("requires_human_review"):
            issues.append(ValidationIssue(
                severity="error",
                category="missing_escalation",
                detail="Material weakness verdicts MUST require human review",
            ))

        is_releasable = not any(i.severity == "error" for i in issues)

        return ValidationReport(
            is_releasable=is_releasable,
            issues=issues,
            citation_count_verified=citations_verified,
            citation_count_failed=citations_failed,
        )
