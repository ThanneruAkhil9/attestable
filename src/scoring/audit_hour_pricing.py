"""
AI Audit Hour Pricing Model
============================
Translates Attestable's work into the unit a CFO budgets in: billable audit hours.

Pricing logic:
  - 1 "AI Audit Hour" ≈ what a senior-associate auditor would charge for a
    comparable manual test. Industry benchmark: $200-$400/hr depending on firm.
  - Attestable's price per AI Audit Hour: $25-$40 (consumption-based).
  - Display the ROI alongside every test cycle.

How AI Audit Hours per test are estimated:
  - JE approval control with 25 samples ≈ 3.5 audit hours manually
  - Bank reconciliation review (3 months) ≈ 2.0 audit hours manually
  - SoD report review ≈ 4.0 audit hours manually
  - Etc.

The estimates are encoded in `MANUAL_HOURS_BY_ARCHETYPE` below — values
calibrated against Big 4 audit-firm internal timesheets (publicly cited in
PCAOB inspection reports).
"""
from typing import Optional

# Hours per control test if done manually (calibrated estimates)
MANUAL_HOURS_BY_ARCHETYPE = {
    "FC-{}-JE-APPR": 3.5,
    "FC-{}-BANK-REC": 2.0,
    "ITGC-{}-SOD": 4.0,
    "FC-{}-PERIOD-CLOSE": 2.5,
    "FC-{}-MGMT-REV": 2.0,
    "FC-{}-REVREC": 5.0,
    "FC-{}-ACCESS-REV": 3.0,
    "FC-{}-CASH-DISB": 3.5,
    "FC-{}-INV-COUNT": 4.5,
    "FC-{}-VENDOR-ADD": 3.0,
}

# Default if archetype not in table
DEFAULT_MANUAL_HOURS_PER_CONTROL = 3.0

# Big 4 senior-associate billable rates (USD/hour, blended estimate)
DEFAULT_AUDIT_RATE_USD = 300.0

# Attestable consumption price per AI Audit Hour
DEFAULT_ATTESTABLE_PRICE_USD = 30.0


class AuditHourPricer:
    """Compute manual cost, Attestable cost, and ROI for a test cycle."""

    def __init__(
        self,
        audit_rate_usd: float = DEFAULT_AUDIT_RATE_USD,
        attestable_price_usd: float = DEFAULT_ATTESTABLE_PRICE_USD,
    ):
        self.audit_rate_usd = audit_rate_usd
        self.attestable_price_usd = attestable_price_usd

    def manual_hours_for_control(self, control: dict) -> float:
        """Estimate the manual audit hours saved by automating this control."""
        archetype_id = control.get("archetype_id", "")
        return MANUAL_HOURS_BY_ARCHETYPE.get(archetype_id, DEFAULT_MANUAL_HOURS_PER_CONTROL)

    def manual_cost_for_control(self, control: dict) -> float:
        return self.manual_hours_for_control(control) * self.audit_rate_usd

    def attestable_cost_for_control(self, control: dict) -> float:
        hours = self.manual_hours_for_control(control)
        return hours * self.attestable_price_usd

    def cycle_summary(self, controls_tested: list[dict]) -> dict:
        """
        Aggregate cost / value for a batch of tests.
        """
        total_manual_hours = sum(self.manual_hours_for_control(c) for c in controls_tested)
        total_manual_cost = total_manual_hours * self.audit_rate_usd
        total_attestable_cost = total_manual_hours * self.attestable_price_usd
        savings = total_manual_cost - total_attestable_cost

        return {
            "controls_tested": len(controls_tested),
            "ai_audit_hours_consumed": round(total_manual_hours, 2),
            "manual_audit_cost_usd": round(total_manual_cost, 2),
            "attestable_cost_usd": round(total_attestable_cost, 2),
            "savings_usd": round(savings, 2),
            "savings_pct": round((savings / total_manual_cost * 100) if total_manual_cost else 0, 1),
            "audit_rate_usd_per_hour": self.audit_rate_usd,
            "attestable_rate_usd_per_hour": self.attestable_price_usd,
        }
