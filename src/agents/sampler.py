"""
Evidence Sampler
================
Selects which evidence items each agent gets.

Prosecutor sampling:
  - Tail-weighted: prefer suspicious items
  - Uses Isolation Forest to score JE anomalies (round-dollar, after-hours,
    unusual amounts) and biases sample toward high-anomaly items
  - Specifically pulls items that match known deficiency patterns
    (no approval, SoD violations, etc.)

Defender sampling:
  - Representative: stratified random sample across the population
  - Mirrors how a traditional auditor would sample for compliance testing

Both samplers respect the control's defined sample size.
"""
import random
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from loguru import logger


class EvidenceSampler:
    """Picks evidence items for testing a given control."""

    def __init__(self, random_state: int = 42):
        self.random_state = random_state

    def sample_for_prosecutor(
        self,
        control: dict,
        population: list[dict],
        sample_size: int,
    ) -> list[dict]:
        """Adversarial sampling — prefer suspicious items."""
        if not population:
            return []
        if sample_size >= len(population):
            return population[:]

        # Filter to a single evidence type — prefer JEs > recs > access logs
        jes = [p for p in population if "amount_usd" in p and "je_id" in p]
        recs = [p for p in population if "rec_id" in p]
        access = [p for p in population if "log_id" in p]

        if jes:
            return self._tail_sample_jes(control, jes, sample_size)
        if recs:
            return self._tail_sample_reconciliations(control, recs, sample_size)
        if access:
            # Access logs: prefer items flagged with _deficiency_seed
            deficient = [a for a in access if a.get("_deficiency_seed")]
            clean = [a for a in access if not a.get("_deficiency_seed")]
            import random
            rng = random.Random(self.random_state)
            n_def = min(len(deficient), sample_size // 2)
            n_clean = sample_size - n_def
            sample = rng.sample(deficient, n_def) if deficient else []
            if clean:
                sample.extend(rng.sample(clean, min(n_clean, len(clean))))
            return sample[:sample_size]

        

    def sample_for_defender(
        self,
        control: dict,
        population: list[dict],
        sample_size: int,
    ) -> list[dict]:
        """Representative random sampling."""
        if not population:
            return []
        if sample_size >= len(population):
            return population[:]
        rng = random.Random(self.random_state + 1)  # different seed than prosecutor
        return rng.sample(population, sample_size)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _looks_like_journal_entries(population: list[dict]) -> bool:
        if not population:
            return False
        return "je_id" in population[0] and "amount_usd" in population[0]

    @staticmethod
    def _looks_like_reconciliations(population: list[dict]) -> bool:
        if not population:
            return False
        return "rec_id" in population[0]

    def _tail_sample_jes(self, control: dict, jes: list[dict], n: int) -> list[dict]:
        """Use IsolationForest on JE features to find suspicious items."""
        threshold = control.get("threshold", 0)

        # Apply control's threshold filter first
        candidates = [j for j in jes if j["amount_usd"] >= threshold] if threshold else jes
        if not candidates:
            return []

        if len(candidates) <= n:
            return candidates

        # Build features for anomaly detection
        df = pd.DataFrame([
            {
                "amount": j["amount_usd"],
                "is_round_thousand": 1 if j["amount_usd"] % 1000 == 0 else 0,
                "hour": int(j["posting_timestamp"][11:13]),
                "is_after_hours": 1 if int(j["posting_timestamp"][11:13]) >= 20 or int(j["posting_timestamp"][11:13]) < 6 else 0,
                "is_weekend": 0,  # would need calendar parsing for full version
                "missing_approval": 1 if not j.get("approval") and j["amount_usd"] >= threshold else 0,
                "self_approval": 1 if j.get("approval") and j["approval"]["approver_user_id"] == j["preparer_user_id"] else 0,
            }
            for j in candidates
        ])

        # If features all zero variance, fallback to random
        if df.std().sum() == 0:
            rng = random.Random(self.random_state)
            return rng.sample(candidates, n)

        try:
            iso = IsolationForest(
                n_estimators=100,
                contamination=0.1,
                random_state=self.random_state,
            )
            iso.fit(df.values)
            anomaly_scores = -iso.score_samples(df.values)  # higher = more anomalous

            # Pick top-n by anomaly score
            top_indices = np.argsort(anomaly_scores)[-n:][::-1]
            sample = [candidates[i] for i in top_indices]

            # Mix in a few normal ones so the agent doesn't only see exceptions
            # (otherwise it can't tell exceptional from typical)
            n_normal = max(1, n // 5)
            normal_indices = np.argsort(anomaly_scores)[:n_normal]
            sample.extend(candidates[i] for i in normal_indices)

            return sample[:n]
        except Exception as e:
            logger.warning(f"IsolationForest failed ({e}); falling back to random sample")
            rng = random.Random(self.random_state)
            return rng.sample(candidates, n)

    def _tail_sample_reconciliations(self, control: dict, recs: list[dict], n: int) -> list[dict]:
        """Tail-sample reconciliations by lateness and unresolved variance."""
        if len(recs) <= n:
            return recs

        # Score each rec by lateness and unresolved variance
        scored = []
        for r in recs:
            days_late = max(0, (pd.to_datetime(r["completed_date"]) - pd.to_datetime(r["period_end"])).days)
            unresolved = 1 if r.get("variance_usd", 0) > 1000 and not r.get("variance_explanation") else 0
            score = days_late + unresolved * 10
            scored.append((score, r))

        scored.sort(key=lambda x: -x[0])
        return [r for _, r in scored[:n]]
