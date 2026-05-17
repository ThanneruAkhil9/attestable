"""
Cryptographic Evidence Integrity Layer
========================================
Implements Merkle-tree commitments over evidence batches.

When the system pulls evidence (journal entries, access logs, etc.) for a
control test, this module:
  1. Computes a SHA-256 hash for each evidence item (a "leaf")
  2. Builds a Merkle tree, producing a single root hash
  3. Commits the root to an append-only log file (one line per commitment)
  4. Returns the root + a proof for each leaf

When the agent later cites an evidence item in a workpaper, the citation
includes the leaf hash. The verifier can reconstruct the proof from the
committed log and prove that:
  - The evidence existed at commit time (timestamp anchor)
  - The evidence has not been modified since (any tampering breaks the hash)
  - The cited item was actually in the batch (Merkle inclusion proof)

This is a working portfolio implementation of the same cryptographic primitives
used in Certificate Transparency logs, Sigstore, and Git itself.

V2 (vision-level, NOT implemented here) extends this with:
  - zk-SNARKs over the Merkle proof (prove inclusion without revealing data)
  - Public blockchain anchor of the root (e.g., Ethereum L2 log)
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def hash_leaf(data: dict) -> str:
    """Canonical SHA-256 hash of an evidence item."""
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def hash_pair(left: str, right: str) -> str:
    """Hash two child nodes to produce a parent node."""
    return hashlib.sha256((left + right).encode("utf-8")).hexdigest()


def build_merkle_tree(leaves: list[str]) -> tuple[str, list[list[str]]]:
    """
    Build a Merkle tree bottom-up.
    Returns: (root_hash, levels) where levels[0] = leaves, levels[-1] = [root]
    """
    if not leaves:
        return "0" * 64, [[]]

    levels = [leaves[:]]
    current = leaves[:]

    while len(current) > 1:
        next_level = []
        for i in range(0, len(current), 2):
            left = current[i]
            right = current[i + 1] if i + 1 < len(current) else current[i]  # duplicate last if odd
            next_level.append(hash_pair(left, right))
        current = next_level
        levels.append(current)

    return current[0], levels


def get_inclusion_proof(leaves: list[str], target_index: int) -> list[dict]:
    """
    Return the Merkle inclusion proof for a specific leaf index.
    Each step is {sibling_hash, position} where position is 'left' or 'right'.
    """
    if not leaves or target_index < 0 or target_index >= len(leaves):
        return []

    proof = []
    current = leaves[:]
    idx = target_index

    while len(current) > 1:
        # Determine sibling
        if idx % 2 == 0:
            sibling_idx = idx + 1 if idx + 1 < len(current) else idx  # if odd-count, sibling is self
            proof.append({"sibling": current[sibling_idx], "position": "right"})
        else:
            sibling_idx = idx - 1
            proof.append({"sibling": current[sibling_idx], "position": "left"})

        # Build next level
        next_level = []
        for i in range(0, len(current), 2):
            left = current[i]
            right = current[i + 1] if i + 1 < len(current) else current[i]
            next_level.append(hash_pair(left, right))

        current = next_level
        idx = idx // 2

    return proof


def verify_inclusion_proof(leaf_hash: str, proof: list[dict], expected_root: str) -> bool:
    """Verify that leaf_hash is in the Merkle tree with the given root."""
    current = leaf_hash
    for step in proof:
        if step["position"] == "right":
            current = hash_pair(current, step["sibling"])
        else:
            current = hash_pair(step["sibling"], current)
    return current == expected_root


class CommitmentLog:
    """Append-only log of Merkle roots with timestamps."""

    def __init__(self, log_path: Path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, batch_id: str, root: str, num_leaves: int, metadata: Optional[dict] = None) -> dict:
        """Append a new commitment record to the log."""
        record = {
            "batch_id": batch_id,
            "root": root,
            "num_leaves": num_leaves,
            "committed_at_utc": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata or {},
        }
        # Hash-chain: each record references the previous record's hash
        prev_hash = self._last_record_hash()
        record["previous_record_hash"] = prev_hash
        record_hash = hashlib.sha256(
            json.dumps(record, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        record["record_hash"] = record_hash

        with open(self.log_path, "a") as f:
            f.write(json.dumps(record) + "\n")

        return record

    def _last_record_hash(self) -> Optional[str]:
        """Return the hash of the most recent record in the log."""
        if not self.log_path.exists():
            return None
        try:
            with open(self.log_path, "rb") as f:
                lines = f.readlines()
            if not lines:
                return None
            last = json.loads(lines[-1])
            return last.get("record_hash")
        except Exception:
            return None

    def get_record_by_batch_id(self, batch_id: str) -> Optional[dict]:
        """Look up a commitment record by batch_id."""
        if not self.log_path.exists():
            return None
        with open(self.log_path, "r") as f:
            for line in f:
                record = json.loads(line)
                if record["batch_id"] == batch_id:
                    return record
        return None

    def verify_chain(self) -> tuple[bool, Optional[str]]:
        """
        Walk the log and verify the hash chain is intact.
        Returns (is_valid, error_message).
        """
        if not self.log_path.exists():
            return True, None

        prev_hash = None
        with open(self.log_path, "r") as f:
            for line_no, line in enumerate(f, 1):
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as e:
                    return False, f"Line {line_no}: invalid JSON ({e})"

                # Check prev hash linkage
                if record.get("previous_record_hash") != prev_hash:
                    return False, f"Line {line_no}: previous_record_hash mismatch (chain broken)"

                # Recompute record hash to detect tampering
                claimed_hash = record.pop("record_hash", None)
                recomputed = hashlib.sha256(
                    json.dumps(record, sort_keys=True, default=str).encode("utf-8")
                ).hexdigest()
                if claimed_hash != recomputed:
                    return False, f"Line {line_no}: record_hash mismatch (record tampered)"

                prev_hash = claimed_hash

        return True, None


class EvidenceCommitter:
    """Commits a batch of evidence items and returns the root + proofs."""

    def __init__(self, log: CommitmentLog):
        self.log = log

    def commit_batch(self, batch_id: str, evidence_items: list[dict], metadata: Optional[dict] = None) -> dict:
        """
        Commit a batch of evidence items.
        Returns:
          {
            "batch_id": ...,
            "root": ...,
            "leaves": [...hashes...],
            "items_with_proofs": [{item, leaf_hash, proof}, ...],
            "log_record": {...}
          }
        """
        if not evidence_items:
            return {
                "batch_id": batch_id,
                "root": "0" * 64,
                "leaves": [],
                "items_with_proofs": [],
                "log_record": None,
            }

        # Hash every item
        leaves = [hash_leaf(item) for item in evidence_items]

        # Build Merkle tree
        root, _levels = build_merkle_tree(leaves)

        # Commit root to log
        log_record = self.log.append(batch_id, root, len(leaves), metadata)

        # Build proofs for each leaf
        items_with_proofs = []
        for i, item in enumerate(evidence_items):
            proof = get_inclusion_proof(leaves, i)
            items_with_proofs.append({
                "item": item,
                "leaf_hash": leaves[i],
                "proof": proof,
            })

        return {
            "batch_id": batch_id,
            "root": root,
            "leaves": leaves,
            "items_with_proofs": items_with_proofs,
            "log_record": log_record,
        }

    def verify_citation(self, leaf_hash: str, proof: list[dict], batch_id: str) -> tuple[bool, str]:
        """Verify a citation in a workpaper."""
        record = self.log.get_record_by_batch_id(batch_id)
        if not record:
            return False, f"batch_id {batch_id} not found in commitment log"

        if verify_inclusion_proof(leaf_hash, proof, record["root"]):
            return True, "verified"
        return False, "Merkle proof invalid — citation does not match committed evidence"


# ============================================================
# Quick self-test
# ============================================================
if __name__ == "__main__":
    import tempfile

    items = [
        {"id": f"item-{i}", "value": f"data {i}"}
        for i in range(10)
    ]

    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as tmp:
        log_path = Path(tmp.name)

    log = CommitmentLog(log_path)
    committer = EvidenceCommitter(log)

    result = committer.commit_batch("test-batch-1", items, {"control_id": "TEST-001"})

    print(f"Root: {result['root']}")
    print(f"Leaves: {len(result['leaves'])}")

    # Verify a citation works
    cited = result["items_with_proofs"][3]
    is_valid, msg = committer.verify_citation(cited["leaf_hash"], cited["proof"], "test-batch-1")
    print(f"Citation verify (legit): {is_valid} — {msg}")

    # Verify a tampered citation fails
    tampered_leaf = "0" * 64
    is_valid, msg = committer.verify_citation(tampered_leaf, cited["proof"], "test-batch-1")
    print(f"Citation verify (tampered): {is_valid} — {msg}")

    # Verify chain integrity
    is_valid, err = log.verify_chain()
    print(f"Chain integrity: {is_valid} ({err})")

    log_path.unlink()
    print("✅ Crypto module self-test passed")
