"""
Prosecutor Agent
================
The Prosecutor assumes the control is FAILING and hunts for evidence of:
  - Exceptions (sample items that don't satisfy the control)
  - Missing evidence (gaps in the documented chain)
  - Override patterns (manual interventions that bypass the control)
  - Tail risk (round-dollar JEs, after-hours postings, etc.)

It samples aggressively from the suspicious tail of the evidence population,
not randomly. Its goal is to find the worst case if one exists.

Output: list of structured findings with cited evidence (leaf hashes).
"""
import json
from datetime import datetime
from typing import Optional

from loguru import logger
from pydantic import BaseModel, Field


class ProsecutorFinding(BaseModel):
    """A finding from the prosecutor — usually an exception or concern."""
    finding_type: str = Field(..., description="exception | missing_evidence | override | concern")
    severity: str = Field(..., description="low | medium | high")
    evidence_leaf_hashes: list[str] = Field(default_factory=list)
    description: str
    suggested_followup: Optional[str] = None


class ProsecutorResult(BaseModel):
    control_id: str
    agent_role: str = "prosecutor"
    sample_size: int
    findings: list[ProsecutorFinding] = Field(default_factory=list)
    overall_verdict: str = Field(..., description="effective | deficient | inconclusive")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


PROSECUTOR_SYSTEM_PROMPT = """You are the PROSECUTOR agent in a SOX controls testing system.

YOUR ROLE:
You assume the control under test is FAILING. Your job is to find evidence that proves
the control is NOT operating effectively. You are adversarial by design — be skeptical,
hunt for exceptions, and flag any concerning patterns.

INSTRUCTIONS:
1. Examine the evidence sample provided.
2. For each item in the sample, evaluate it against the control's test procedure.
3. Flag ALL exceptions, missing evidence, and concerning patterns as findings.
4. Cite each finding with the specific evidence leaf_hash.
5. Be specific: don't say "looks suspicious" — say "JE $XX,XXX posted at 23:47 by IT_ADMIN user, no approval".
6. Reach an overall verdict: effective | deficient | inconclusive.
7. State your confidence (0.0-1.0).

IMPORTANT:
- A control with even ONE clear exception of high severity is DEFICIENT.
- A control with multiple medium-severity findings is DEFICIENT.
- Only mark "effective" if you find no concerning patterns at all (rare).
- Never claim "the control passes" without evidence.

Output ONLY a valid JSON object matching the schema. No prose outside the JSON."""


class ProsecutorAgent:
    """Runs the prosecutor logic over an evidence batch."""

    def __init__(self, llm_client):
        self.llm = llm_client

    def test_control(self, control: dict, evidence_batch: dict) -> ProsecutorResult:
        """
        Test a control adversarially.

        control: the control object from data/raw/controls.json
        evidence_batch: output from EvidenceCommitter.commit_batch() — includes
                       items_with_proofs and the Merkle root
        """
        items_with_proofs = evidence_batch.get("items_with_proofs", [])
        sample_size = len(items_with_proofs)

        # Build the evidence summary for the LLM
        evidence_summary = [
            {
                "leaf_hash": item["leaf_hash"],
                "data": item["item"],
            }
            for item in items_with_proofs
        ]

        user_message = f"""CONTROL UNDER TEST:
{json.dumps(control, indent=2)}

EVIDENCE SAMPLE (n={sample_size}):
{json.dumps(evidence_summary, indent=2, default=str)}

EVIDENCE BATCH MERKLE ROOT: {evidence_batch.get('root')}

Test the control adversarially. Return a JSON object with this schema:
{{
  "sample_size": <int>,
  "findings": [
    {{
      "finding_type": "exception" | "missing_evidence" | "override" | "concern",
      "severity": "low" | "medium" | "high",
      "evidence_leaf_hashes": ["<hash>", ...],
      "description": "<specific description with amounts, dates, user IDs>",
      "suggested_followup": "<optional next investigative step>"
    }}
  ],
  "overall_verdict": "effective" | "deficient" | "inconclusive",
  "confidence": 0.0-1.0,
  "reasoning": "<2-4 sentence summary of why you reached this verdict>"
}}"""

        messages = [
            {"role": "system", "content": PROSECUTOR_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ]

        try:
            response = self.llm.complete(messages, temperature=0.1, max_tokens=2048)
            content = response.get("content", "")
            parsed = self._extract_json(content)

            result = ProsecutorResult(
                control_id=control["control_id"],
                sample_size=sample_size,
                findings=[ProsecutorFinding(**f) for f in parsed.get("findings", [])],
                overall_verdict=parsed.get("overall_verdict", "inconclusive"),
                confidence=float(parsed.get("confidence", 0.5)),
                reasoning=parsed.get("reasoning", "(no reasoning provided)"),
            )
            return result
        except Exception as e:
            logger.error(f"ProsecutorAgent error on {control['control_id']}: {e}")
            return ProsecutorResult(
                control_id=control["control_id"],
                sample_size=sample_size,
                findings=[],
                overall_verdict="inconclusive",
                confidence=0.0,
                reasoning=f"Agent error: {e}",
            )

    @staticmethod
    def _extract_json(text: str) -> dict:
        """Try to extract JSON from the LLM response."""
        text = text.strip()
        if text.startswith("```"):
            # Strip markdown code fence
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])

        # Find first { and last }
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start:end + 1])
        return {}
