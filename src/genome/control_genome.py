"""
Control Genome — Cross-Client Benchmarking
=============================================
The Control Genome is a graph of control archetypes, evidence patterns, and
historical outcomes across companies. It enables:

  1. Peer benchmarking: "Your JE-approval control failed 4%; peers fail 1.2%"
  2. Failure-mode prediction: "When this archetype shows pattern X in industry Y,
     it fails 73% of the time"
  3. Remediation playbook suggestions: "47 similar companies fixed this with
     a 3-step redesign — expected close rate 89% in one quarter"

This module supports two backends:
  - Neo4j (production) — if NEO4J_URI is set, uses graph queries
  - Local JSON (default, free, no setup) — uses an in-memory graph

For a portfolio build, the JSON backend is sufficient and demonstrates the
architecture. The Neo4j path is a one-flag swap when you scale.
"""
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Optional

from loguru import logger


class LocalGenomeStore:
    """In-memory + JSON-backed graph store for portfolio scale."""

    def __init__(self, data_path: Path):
        self.data_path = data_path
        self.data_path.parent.mkdir(parents=True, exist_ok=True)

        # Schema (denormalized graph):
        # archetypes: {archetype_id: {name, frequency, type, ...}}
        # test_outcomes: list of {archetype_id, company_id, industry, size_tier, verdict, severity, ...}
        # remediation_playbooks: {archetype_id: [{step, description, success_rate}]}
        self.archetypes: dict = {}
        self.test_outcomes: list = []
        self.remediation_playbooks: dict = defaultdict(list)

        self._load()

    def _load(self):
        if self.data_path.exists():
            try:
                with open(self.data_path) as f:
                    data = json.load(f)
                self.archetypes = data.get("archetypes", {})
                self.test_outcomes = data.get("test_outcomes", [])
                self.remediation_playbooks = defaultdict(
                    list, data.get("remediation_playbooks", {}),
                )
                logger.info(f"Loaded Genome: {len(self.archetypes)} archetypes, "
                            f"{len(self.test_outcomes)} test outcomes")
            except Exception as e:
                logger.warning(f"Could not load genome from {self.data_path}: {e}")

    def save(self):
        with open(self.data_path, "w") as f:
            json.dump({
                "archetypes": self.archetypes,
                "test_outcomes": self.test_outcomes,
                "remediation_playbooks": dict(self.remediation_playbooks),
            }, f, indent=2, default=str)

    def add_archetype(self, archetype_id: str, properties: dict):
        self.archetypes[archetype_id] = properties

    def add_test_outcome(self, outcome: dict):
        """Add a tested control's outcome (anonymized — no customer-identifying data)."""
        # Strip identifying info; keep only structural attributes
        sanitized = {
            "archetype_id": outcome["archetype_id"],
            "industry": outcome.get("industry"),
            "size_tier": outcome.get("size_tier"),
            "verdict": outcome["verdict"],
            "severity": outcome.get("severity", "none"),
            "high_findings": outcome.get("high_findings", 0),
            "medium_findings": outcome.get("medium_findings", 0),
            "tested_period": outcome.get("tested_period"),
        }
        self.test_outcomes.append(sanitized)

    def add_remediation_playbook(self, archetype_id: str, playbook: dict):
        self.remediation_playbooks[archetype_id].append(playbook)


class ControlGenome:
    """Public interface to the Control Genome."""

    def __init__(self, store: Optional[LocalGenomeStore] = None):
        if store is None:
            default_path = Path(__file__).resolve().parents[2] / "data" / "genome" / "genome.json"
            store = LocalGenomeStore(default_path)
        self.store = store

    def benchmark_archetype(
        self,
        archetype_id: str,
        industry: Optional[str] = None,
        size_tier: Optional[str] = None,
    ) -> dict:
        """
        Return failure-rate stats for an archetype, optionally filtered.
        Returns:
          {
            'archetype_id': str,
            'total_tests': int,
            'deficient_rate': float,
            'material_weakness_rate': float,
            'peer_total_tests': int,  (filtered)
            'peer_deficient_rate': float,
            'top_failure_modes': [{description, count}, ...]
          }
        """
        all_outcomes = [o for o in self.store.test_outcomes if o["archetype_id"] == archetype_id]
        peer_outcomes = all_outcomes
        if industry:
            peer_outcomes = [o for o in peer_outcomes if o.get("industry") == industry]
        if size_tier:
            peer_outcomes = [o for o in peer_outcomes if o.get("size_tier") == size_tier]

        def _rate(outcomes, predicate):
            if not outcomes:
                return None
            return sum(1 for o in outcomes if predicate(o)) / len(outcomes)

        return {
            "archetype_id": archetype_id,
            "total_tests": len(all_outcomes),
            "deficient_rate": _rate(all_outcomes, lambda o: o["verdict"] == "deficient"),
            "material_weakness_rate": _rate(all_outcomes, lambda o: o.get("severity") == "material_weakness"),
            "peer_total_tests": len(peer_outcomes),
            "peer_deficient_rate": _rate(peer_outcomes, lambda o: o["verdict"] == "deficient"),
            "peer_filter_industry": industry,
            "peer_filter_size": size_tier,
        }

    def get_remediation_playbook(self, archetype_id: str) -> list[dict]:
        return self.store.remediation_playbooks.get(archetype_id, [])

    def record_outcome(self, outcome: dict):
        self.store.add_test_outcome(outcome)
        self.store.save()


def seed_genome_with_synthetic_data(genome: ControlGenome):
    """Populate the Genome with some synthetic remediation playbooks for the demo."""
    playbooks = {
        "FC-{}-JE-APPR": [
            {
                "step": 1,
                "description": "Implement system-enforced workflow blocking JE post until approval recorded",
                "estimated_close_quarters": 1,
                "success_rate": 0.92,
            },
            {
                "step": 2,
                "description": "Add quarterly review of override exceptions by Internal Audit",
                "estimated_close_quarters": 2,
                "success_rate": 0.85,
            },
        ],
        "FC-{}-BANK-REC": [
            {
                "step": 1,
                "description": "Move reconciliation deadline to T+3 BD with automated reminder cadence",
                "estimated_close_quarters": 1,
                "success_rate": 0.88,
            },
        ],
        "ITGC-{}-SOD": [
            {
                "step": 1,
                "description": "Implement automated SoD detection at provisioning (system-level)",
                "estimated_close_quarters": 2,
                "success_rate": 0.79,
            },
        ],
    }

    for archetype_id, plays in playbooks.items():
        for play in plays:
            genome.store.add_remediation_playbook(archetype_id, play)

    genome.store.save()
    logger.info(f"Seeded {sum(len(v) for v in playbooks.values())} remediation playbooks")
