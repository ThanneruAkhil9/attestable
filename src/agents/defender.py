"""
Defender Agent
==============
The Defender assumes the control is OPERATING EFFECTIVELY and looks for
evidence that it is, in fact, working as designed:
  - Sample items that satisfy the control criteria
  - Documented approval chains
  - Reconciliations completed on time
  - Reviewer sign-offs present

It samples representatively (not from the suspicious tail) and looks for
the absence of concerning patterns.

Output: list of structured findings supporting effectiveness.
"""
import json
from datetime import datetime
from typing import Optional

from loguru import logger
from pydantic import BaseModel, Field


class DefenderFinding(BaseModel):
    finding_type: str = Field(..., description="compliance | strong_evidence | minor_concern")
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_leaf_hashes: list[str] = Field(default_factory=list)
    description: str


class DefenderResult(BaseModel):
    control_id: str
    agent_role: str = "defender"
    sample_size: int
    findings: list[DefenderFinding] = Field(default_factory=list)
    overall_verdict: str = Field(..., description="effective | deficient | inconclusive")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


DEFENDER_SYSTEM_PROMPT = """You are the DEFENDER agent in a SOX controls testing system.

YOUR ROLE:
You assume the control under test is OPERATING EFFECTIVELY. Your job is to find
evidence that the control is working as designed. Be thorough and fact-based,
but maintain your stance unless overwhelming evidence forces otherwise.

INSTRUCTIONS:
1. Examine the evidence sample provided.
2. For each item, evaluate whether it satisfies the control's test procedure.
3. Document items that COMPLY with the control as compliance findings.
4. Note any minor concerns honestly, but do not over-weight them.
5. Cite each finding with the specific evidence leaf_hash.
6. Reach an overall verdict: effective | deficient | inconclusive.
7. State your confidence (0.0-1.0).

IMPORTANT:
- If the majority of items comply and exceptions are minor/explained, mark "effective".
- Mark "deficient" only if exceptions are clearly material and unmitigated.
- Be honest — if the evidence overwhelmingly shows failure, do not pretend otherwise.
- You are not a defense attorney lying to the jury. You are a defender of the control
  who follows the evidence.

Output ONLY a valid JSON object matching the schema."""


class DefenderAgent:
    """Runs the defender logic over an evidence batch."""

    def __init__(self, llm_client):
        self.llm = llm_client

    def test_control(self, control: dict, evidence_batch: dict) -> DefenderResult:
        items_with_proofs = evidence_batch.get("items_with_proofs", [])
        sample_size = len(items_with_proofs)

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

Test the control assuming effective operation. Return a JSON object:
{{
  "sample_size": <int>,
  "findings": [
    {{
      "finding_type": "compliance" | "strong_evidence" | "minor_concern",
      "confidence": 0.0-1.0,
      "evidence_leaf_hashes": ["<hash>", ...],
      "description": "<specific description>"
    }}
  ],
  "overall_verdict": "effective" | "deficient" | "inconclusive",
  "confidence": 0.0-1.0,
  "reasoning": "<summary>"
}}"""

        messages = [
            {"role": "system", "content": DEFENDER_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ]

        try:
            response = self.llm.complete(messages, temperature=0.1, max_tokens=2048)
            content = response.get("content", "")
            parsed = self._extract_json(content)

            result = DefenderResult(
                control_id=control["control_id"],
                sample_size=sample_size,
                findings=[DefenderFinding(**f) for f in parsed.get("findings", [])],
                overall_verdict=parsed.get("overall_verdict", "inconclusive"),
                confidence=float(parsed.get("confidence", 0.5)),
                reasoning=parsed.get("reasoning", "(no reasoning provided)"),
            )
            return result
        except Exception as e:
            logger.error(f"DefenderAgent error on {control['control_id']}: {e}")
            return DefenderResult(
                control_id=control["control_id"],
                sample_size=sample_size,
                findings=[],
                overall_verdict="inconclusive",
                confidence=0.0,
                reasoning=f"Agent error: {e}",
            )

    @staticmethod
    def _extract_json(text: str) -> dict:
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start:end + 1])
        return {}
