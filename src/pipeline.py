"""
Attestable Pipeline — End-to-End Orchestrator
==============================================
Wires together: data loading → evidence sampling → cryptographic commitment →
Prosecutor agent → Defender agent → Tribunal → Guardrails → Genome update →
Output workpaper.

Usage:
    pipeline = AttestablePipeline()
    report = pipeline.test_control(control_id="CO-001-FC-001-JE-APPR-01")
"""
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from loguru import logger
from pydantic import BaseModel, Field

from src.agents.llm_client import LLMClient
from src.agents.prosecutor import ProsecutorAgent, ProsecutorResult
from src.agents.defender import DefenderAgent, DefenderResult
from src.agents.sampler import EvidenceSampler
from src.tribunal.tribunal import Tribunal, TribunalVerdict
from src.crypto.merkle import CommitmentLog, EvidenceCommitter
from src.genome.control_genome import ControlGenome, seed_genome_with_synthetic_data
from src.guardrails.workpaper_validator import WorkpaperGuardrails, ValidationReport
from src.scoring.audit_hour_pricing import AuditHourPricer
from src.observability.langfuse_client import get_langfuse_client


class ControlTestResult(BaseModel):
    """Final output of testing one control."""
    control: dict
    company: dict
    evidence_batch_id: str
    evidence_merkle_root: str
    sample_size: int
    prosecutor: dict
    defender: dict
    tribunal: dict
    guardrail_report: dict
    pricing: dict
    genome_benchmark: Optional[dict] = None
    elapsed_seconds: float


class AttestablePipeline:
    """The end-to-end Attestable testing pipeline."""

    def __init__(self, data_dir: Optional[Path] = None):
        if data_dir is None:
            data_dir = Path(__file__).resolve().parent.parent / "data"
        self.data_dir = data_dir
        self.raw_dir = data_dir / "raw"
        self.evidence_dir = data_dir / "evidence"
        self.genome_dir = data_dir / "genome"

        for d in (self.evidence_dir, self.genome_dir):
            d.mkdir(parents=True, exist_ok=True)

        logger.info("Initializing Attestable pipeline...")

        # Load all raw data
        self.companies = self._load_json("companies.json")
        self.users = self._load_json("users.json")
        self.controls = self._load_json("controls.json")
        self.journal_entries = self._load_json("journal_entries.json")
        self.access_log = self._load_json("access_log.json")
        self.reconciliations = self._load_json("reconciliations.json")

        # Build lookup tables
        self._company_lookup = {c["company_id"]: c for c in self.companies}
        self._control_lookup = {c["control_id"]: c for c in self.controls}

        logger.info(f"   Loaded {len(self.companies)} companies, "
                    f"{len(self.controls)} controls, "
                    f"{len(self.journal_entries)} JEs")

        # Initialize components
        log_path = self.evidence_dir / "commitment_log.jsonl"
        self.commitment_log = CommitmentLog(log_path)
        self.evidence_committer = EvidenceCommitter(self.commitment_log)
        self.sampler = EvidenceSampler()
        self.llm = LLMClient()
        self.prosecutor = ProsecutorAgent(self.llm)
        self.defender = DefenderAgent(self.llm)
        self.tribunal = Tribunal()
        self.guardrails = WorkpaperGuardrails(self.evidence_committer)
        self.pricer = AuditHourPricer()
        self.genome = ControlGenome()
        self.langfuse = get_langfuse_client()

        # Seed the genome with playbooks if empty
        if not self.genome.store.archetypes:
            seed_genome_with_synthetic_data(self.genome)

        logger.info("✅ Pipeline ready")

    def _load_json(self, filename: str) -> list:
        path = self.raw_dir / filename
        if not path.exists():
            logger.warning(f"Missing data file: {path} — run setup_all.py first")
            return []
        with open(path) as f:
            return json.load(f)

    def _get_evidence_population(self, control: dict) -> list[dict]:
        """Return all evidence items relevant to this control's company + type."""
        company_id = control["company_id"]
        evidence_types = control.get("evidence_types", [])

        population = []
        if "journal_entry" in evidence_types or "approval_record" in evidence_types:
            jes = [j for j in self.journal_entries if j["company_id"] == company_id]
            population.extend(jes)
        if "bank_reconciliation" in evidence_types:
            recs = [r for r in self.reconciliations if r["company_id"] == company_id]
            population.extend(recs)
        if "access_log" in evidence_types or "role_matrix" in evidence_types:
            logs = [l for l in self.access_log if l["company_id"] == company_id]
            population.extend(logs)

        return population

    def test_control(self, control_id: str) -> ControlTestResult:
        """Run the full Attestable testing pipeline on one control."""
        start = datetime.now()

        control = self._control_lookup.get(control_id)
        if not control:
            raise ValueError(f"Unknown control_id: {control_id}")

        company = self._company_lookup[control["company_id"]]

        logger.info(f"Testing {control_id} for {company['name']} ({company['industry']})")

        trace = self.langfuse.trace(name=f"attestable.test_control.{control_id}")

        # ----- Step 1: Get evidence population -----
        population = self._get_evidence_population(control)
        if not population:
            logger.warning(f"No evidence population available for {control_id}")
            empty_eval = ControlTestResult(
                control=control,
                company=company,
                evidence_batch_id="",
                evidence_merkle_root="",
                sample_size=0,
                prosecutor={"control_id": control_id, "overall_verdict": "inconclusive", "reasoning": "No evidence available"},
                defender={"control_id": control_id, "overall_verdict": "inconclusive", "reasoning": "No evidence available"},
                tribunal={"verdict": "inconclusive", "severity": "none"},
                guardrail_report={"is_releasable": False, "citation_count_verified": 0, "citation_count_failed": 0, "issues": [{"severity": "error", "category": "no_evidence", "detail": "No evidence population available"}]},
                pricing=self.pricer.cycle_summary([control]),
                elapsed_seconds=(datetime.now() - start).total_seconds(),
            )
            return empty_eval

        # ----- Step 2: Sample for Prosecutor and Defender -----
        sample_size = min(control.get("sample_size", 10), 10)
        prosecutor_sample = self.sampler.sample_for_prosecutor(control, population, sample_size)
        defender_sample = self.sampler.sample_for_defender(control, population, sample_size)
        combined_sample = prosecutor_sample + [
            s for s in defender_sample
            if s.get("je_id", s.get("rec_id", s.get("log_id"))) not in
            {s2.get("je_id", s2.get("rec_id", s2.get("log_id"))) for s2 in prosecutor_sample}
        ]

        # ----- Step 3: Commit evidence cryptographically -----
        batch_id = f"{control_id}-{int(start.timestamp())}"
        commitment = self.evidence_committer.commit_batch(
            batch_id=batch_id,
            evidence_items=combined_sample,
            metadata={
                "control_id": control_id,
                "company_id": company["company_id"],
                "tested_at": start.isoformat(),
            },
        )
        logger.info(f"   Committed {len(combined_sample)} evidence items → root {commitment['root'][:12]}...")

        # ----- Step 4: Run Prosecutor (over prosecutor's items only) -----
        prosecutor_evidence_batch = {
            "root": commitment["root"],
            "items_with_proofs": [
                ic for ic in commitment["items_with_proofs"]
                if ic["item"] in prosecutor_sample
            ],
        }
        prosecutor_result = self.prosecutor.test_control(control, prosecutor_evidence_batch)
        logger.info(f"   Prosecutor: {prosecutor_result.overall_verdict} (conf {prosecutor_result.confidence:.2f}, {len(prosecutor_result.findings)} findings)")

        # ----- Step 5: Run Defender (over defender's items only) -----
        defender_evidence_batch = {
            "root": commitment["root"],
            "items_with_proofs": [
                ic for ic in commitment["items_with_proofs"]
                if ic["item"] in defender_sample
            ],
        }
        defender_result = self.defender.test_control(control, defender_evidence_batch)
        logger.info(f"   Defender: {defender_result.overall_verdict} (conf {defender_result.confidence:.2f}, {len(defender_result.findings)} findings)")

        # ----- Step 6: Tribunal adjudication -----
        tribunal_verdict = self.tribunal.adjudicate(prosecutor_result, defender_result)
        logger.info(f"   Tribunal: {tribunal_verdict.verdict} — severity {tribunal_verdict.severity} "
                    f"(conf {tribunal_verdict.confidence:.2f}, agreement={tribunal_verdict.agreement})")

        # ----- Step 7: Validate workpaper via guardrails -----
        cited_evidence = []
        all_cited_hashes = set()
        for f in prosecutor_result.findings:
            all_cited_hashes.update(f.evidence_leaf_hashes)
        for f in defender_result.findings:
            all_cited_hashes.update(f.evidence_leaf_hashes)

        for cited_hash in all_cited_hashes:
            for ic in commitment["items_with_proofs"]:
                if ic["leaf_hash"] == cited_hash:
                    cited_evidence.append({
                        "leaf_hash": cited_hash,
                        "proof": ic["proof"],
                        "batch_id": batch_id,
                    })
                    break

        guardrail_report = self.guardrails.validate(
            tribunal_verdict=tribunal_verdict.model_dump(),
            cited_evidence=cited_evidence,
        )
        logger.info(f"   Guardrails: {guardrail_report.summary()}")

        # ----- Step 8: Update Genome with anonymized outcome -----
        self.genome.record_outcome({
            "archetype_id": control["archetype_id"],
            "industry": company["industry"],
            "size_tier": company["size_tier"],
            "verdict": tribunal_verdict.verdict,
            "severity": tribunal_verdict.severity,
            "high_findings": tribunal_verdict.high_severity_findings_count,
            "medium_findings": tribunal_verdict.medium_severity_findings_count,
            "tested_period": date.today().isoformat(),
        })

        benchmark = self.genome.benchmark_archetype(
            archetype_id=control["archetype_id"],
            industry=company["industry"],
            size_tier=company["size_tier"],
        )

        # ----- Step 9: Pricing -----
        pricing = self.pricer.cycle_summary([control])

        elapsed = (datetime.now() - start).total_seconds()

        return ControlTestResult(
            control=control,
            company=company,
            evidence_batch_id=batch_id,
            evidence_merkle_root=commitment["root"],
            sample_size=len(combined_sample),
            prosecutor=prosecutor_result.model_dump(),
            defender=defender_result.model_dump(),
            tribunal=tribunal_verdict.model_dump(),
            guardrail_report=guardrail_report.model_dump(),
            pricing=pricing,
            genome_benchmark=benchmark,
            elapsed_seconds=elapsed,
        )

    def test_controls_for_company(self, company_id: str, max_controls: int = 5) -> list[ControlTestResult]:
        """Test multiple controls for a single company (quarterly cycle simulation)."""
        company_controls = [c for c in self.controls if c["company_id"] == company_id][:max_controls]
        results = []
        for c in company_controls:
            try:
                results.append(self.test_control(c["control_id"]))
            except Exception as e:
                logger.error(f"Failed to test {c['control_id']}: {e}")
        return results
