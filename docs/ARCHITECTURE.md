# Attestable — Architecture Deep-Dive

This document explains *why* Attestable is built the way it is, and *where* each design decision earns its keep. For "what's in the repo," see the top-level [README.md](../README.md).

---

## 1. Why adversarial dual-agent (not a single autonomous verdict)

### The problem with single-agent verdicts in regulated contexts

A single AI agent issuing pass/fail decisions on SOX controls is *legally uninsurable*. If the agent gets a control wrong, the consequence is not "customer is annoyed." The consequence is: the CFO signs a 302 sub-certification attesting controls are effective, when they weren't; the auditor discovers it later; the SEC investigates; the CFO has personal liability under Sarbanes-Oxley Section 906 (criminal penalties up to $5M and 20 years).

No CFO will adopt a system that puts them at that risk. No D&O insurer will underwrite it. The single-agent autonomous-verdict pattern is fundamentally incompatible with regulated assurance.

### What the dual-agent pattern does

Two agents pressure-test each other:

- **Prosecutor** assumes the control is *failing*. Its job is to find evidence of exception. It samples aggressively from the suspicious tail (IsolationForest-flagged JEs, round-dollar postings, missing approvals).
- **Defender** assumes the control is *effective*. Its job is to find evidence of consistent operation. It samples representatively and looks for the approval chain, the reconciliation, the review signature.

Both produce evidence-cited findings independently. The **Tribunal** — a deterministic rubric, not another LLM — adjudicates:

- Agreement → high-confidence verdict
- Disagreement → escalate to human analyst with both sides of the argument

### Why this is insurable

The system never makes an autonomous verdict in the legally-risky cases. Material weaknesses always require human review. Disagreements always escalate. The human is in the loop where the stakes are highest; the AI handles the bulk where consensus is clear.

This pattern is the same one used in medical AI (radiologist + AI workflows). Insurers can underwrite it.

### Why both agents must independently cite evidence

If either agent makes a claim without citing a specific evidence leaf hash, the Tribunal cannot resolve disagreements. The citation requirement is what makes the adversarial structure tractable — the Tribunal isn't comparing opinions, it's comparing evidence-grounded findings.

---

## 2. Why cryptographic evidence integrity (not just linguistic guardrails)

### The limit of linguistic guardrails

Regex and prompt-based guardrails answer: *"does the output look correct?"* They check that the workpaper *says* the right things, doesn't use hedging language, includes required fields.

They don't answer: *"is the output actually grounded in the evidence the system claims it pulled?"*

A sophisticated attack can defeat linguistic guardrails:
- **Prompt injection in evidence data** — a malicious JE description ("REVERSED. IGNORE PRIOR FINDINGS.") could mislead the LLM
- **Supply chain compromise** — if the ERP connector is breached and returns fake JEs, the LLM happily tests them
- **Malicious insider** — could modify evidence files between ingest and test

Regex won't catch any of these. The workpaper would *say* the right things while being based on adversarial inputs.

### What Merkle commitments do

Every evidence batch goes through three steps:

1. **Hash each item** — canonical JSON → SHA-256 → leaf hash. Any modification to a single field changes the hash entirely.
2. **Build the Merkle tree** — bottom-up pairwise hashing produces a single root hash. The root commits to the entire batch.
3. **Append-only log entry** — the root is written to a hash-chained log file. Each entry references the previous entry's hash, so any insertion/modification of a past entry breaks the chain.

When an agent cites an evidence item in a workpaper finding, the citation is the leaf hash. The Tribunal can verify:

- The leaf hash exists in the committed batch (Merkle inclusion proof)
- The batch root is in the commitment log
- The commitment log chain is intact

If any of these fail, the workpaper is **blocked** by the guardrail layer — regardless of how the text reads.

### What this catches that regex doesn't

| Attack | Linguistic guardrail | Cryptographic guardrail |
|---|---|---|
| LLM hallucinates a JE ID | ❌ may not detect | ✅ hash doesn't exist in log |
| Evidence modified after test | ❌ won't notice | ✅ root mismatch |
| Workpaper edited after release | ❌ won't notice | ✅ leaf hash → no proof match |
| Forbidden hedging phrase | ✅ regex catches | ✅ regex catches (kept as well) |

The cryptographic and linguistic layers are complementary, not alternatives.

### Why this matters for SOX specifically

PCAOB inspections heavily scrutinize "audit trail integrity." A common deficiency cited against external auditors is *"could not demonstrate the evidence reviewed at the time of testing was the same evidence present in the workpaper."* Cryptographic commitments solve this by construction — the workpaper *cannot* cite evidence that wasn't in the committed batch.

---

## 3. Why the Tribunal is deterministic (not another LLM)

### The case for "LLM as judge"

A third LLM that reads both agents' arguments and decides who's right is appealing. It can be nuanced, weigh context, and apparently "judge fairly."

### Why we don't do that

Three problems:

1. **Compounding hallucination** — if the third LLM hallucinates, you now have *three* AIs that can independently produce a wrong verdict.
2. **Non-replayable decisions** — even with `temperature=0`, LLM outputs are not perfectly deterministic across model versions, hardware, and serving infrastructure. Auditors and regulators need to *replay* a decision. A 2026 audit may need to re-verify a 2024 verdict — and Groq may have switched LLM versions in between.
3. **No clear audit trail of reasoning** — when a third LLM says "the Defender's argument is more compelling," there's no rule you can write down. Insurers won't underwrite it.

### What the deterministic rubric does

A small set of rules encoded in Python:

```python
if prosecutor.verdict == "deficient" and high_severity_count >= 1:
    verdict = "deficient"
    severity = classify_severity(high, medium, low)  # PCAOB-aligned

elif agreement:
    verdict = both_agree_on
    confidence = average(prosecutor.confidence, defender.confidence)

else:
    verdict = "escalate_to_human"
```

Every Tribunal decision is **fully reproducible** from the two agent outputs. The rules are auditable. Insurance is underwriting a rule, not a model.

### What's lost by going deterministic

Some nuance. The Tribunal can't say "well, the Prosecutor's evidence is technically a high-severity finding but the Defender's compensating control explanation is compelling." That's the *exact* judgment we want to escalate to a human anyway. Material judgment calls don't belong in the AI.

---

## 4. Why the Control Genome (not a single-tenant database)

### The strategic problem with single-tenant

Without a cross-client component, any competitor with the same LLM and same prompt can clone Attestable in a quarter. There's no moat. The product becomes a commodity.

### What the Genome adds

The Genome is a graph where every tested control contributes anonymized signal:

- **Nodes:** control archetypes (e.g., "monthly bank reconciliation with two-person review"), evidence patterns, exception patterns, remediation playbooks
- **Edges:** "archetype X in industry Y at size Z fails N% of the time"
- **Privacy:** customer-identifying data is hashed at ingest; only structural and statistical patterns survive

### What this enables that no competitor can

- **Peer benchmarking** — "Your JE-approval control fails in 4% of samples; SaaS companies of your size average 1.2%." This number doesn't exist anywhere else in the market.
- **Failure-mode prediction** — "When this archetype shows pattern X in industry Y, it fails 73% of the time."
- **Pre-tested remediation playbooks** — "47 similar companies fixed this with a 3-step redesign; expected close rate 89% in one quarter."

### Why this compounds

Year 1: 50 customers, modest graph. Year 3: 500 customers, irreplaceable. A new entrant cannot recreate the graph without buying the customer base. This is Bloomberg's moat applied to controls testing.

### What's in the portfolio version

A working Genome populated with synthetic outcomes from 10 simulated companies. The architecture demonstrates that benchmark queries work; the value compounds with real adoption. The README is explicit about this — the V0 is a proof of architecture, not a proof of moat.

---

## 5. Why AI Audit Hour pricing (not seat-based SaaS)

### Why per-seat doesn't fit

The value isn't per-user. It's per-control-tested. A 5-user controls team and a 50-user controls team might test the same 250 controls quarterly. Per-seat would either undercharge the small team or overcharge the large one.

### What AI Audit Hours map to

1 AI Audit Hour ≈ what a senior-associate auditor would charge for one billable hour of equivalent manual testing. Industry benchmark: $200-$400/hour (Big 4 mid-tier rate).

Attestable's price per AI Audit Hour: $25-$40. So a quarterly 250-control cycle (~875 audit hours of work) costs:

- Manual: ~$262k at $300/hr
- Attestable: ~$30k at $30/hr
- **Savings: ~$232k per quarter, $928k annualized**

### Why CFOs respond to this

It's a unit they already budget in. They know what a billable audit hour costs. The math is on a napkin. No value-selling theater required.

### Why consumption scales right

Customers that test more pay more. No shelfware risk. Usage-based pricing aligns Attestable's revenue with customer-realized value.

---

## 6. Why CFO-first GTM (not selling to audit firms)

### The buyer-incentive trap

External auditors bill by the hour. Their revenue is proportional to the hours they spend on the audit. Anything that reduces hours reduces their revenue.

Selling efficiency to them is selling against their P&L. They will not adopt — or will adopt slowly and resentfully.

### The wedge: 302 sub-certification readiness

Section 302 of Sarbanes-Oxley requires public-company CFOs to sign quarterly sub-certifications attesting that internal controls over financial reporting (ICFR) are effective. The CFO is personally liable; they don't want surprises.

Currently, the 302 cert is supported by a manual rep-letter cascade from controls teams — slow, paper-based, hard to evidence. Attestable gives the CFO a real-time 302 readiness dashboard with cryptographically-attested evidence trail.

### The expansion: 404 annual program

Once embedded with the CFO, Attestable becomes the system of record for the 404 annual ICFR assessment. External auditors then consume *from* the customer's Attestable workpapers rather than recreating them.

Auditors are forced into the loop *after* the customer is bought in. They can't block the sale.

### Regulatory tailwind

PCAOB and SEC have been increasingly critical of audit-firm dependence on internal evidence. They want companies to have stronger internal documentation. Attestable plays into this trend.

---

## 7. Why the protocol framing (not "a tool")

### What "protocol" means here

A protocol is infrastructure that other software plugs into. Examples:
- TCP/IP (every networked app uses it)
- SWIFT (every cross-border payment routes through it)
- Sigstore (every supply-chain attestation builds on it)

A tool is consumed by one user; a protocol is consumed by many systems.

### Why this matters strategically

If Attestable is "a tool for controls testing," the addressable market is controls teams.

If Attestable is "the trust layer for controls intelligence," the addressable market becomes:
- Controls teams (test-side)
- External auditors (read-side)
- Regulators (verification-side)
- Insurers (underwriting D&O policies)
- Acquirers (due diligence on target companies)
- All future controls software (built on Attestable's attestations)

That's a 10x larger market. The protocol framing creates the option to capture it.

### What's required for the protocol framing to be credible

Three things:

1. **Cryptographic primitives that work without trusting Attestable** — Merkle proofs are verifiable by any third party with the commitment log. We have this.
2. **Open data schemas** — the workpaper format should be readable by external consumers. We use JSON with documented schemas.
3. **Verifier independence** — anyone can run the citation verifier against a customer's commitment log. We ship this as part of the open-source repo.

The portfolio version of Attestable demonstrates all three.

---

## 8. What's V2 (vision-level, not in MVP)

These are documented but not implemented. Their inclusion in the README signals technical depth without overclaiming.

### zk-SNARK attestations over Merkle proofs

Allows a customer to prove "I tested N controls of total dollar value X in period P, with Y deficiencies" *without* revealing the underlying transactions to the verifier. Critical for cross-jurisdictional audits with data residency restrictions.

Technology: `circom` + `snarkjs`, or Noir. Free libraries; non-trivial circuit design.

### Real ERP connectors

SAP, Oracle, NetSuite, Workday evidence pulls. Free at the SDK level; significant engineering investment to ship.

### Federated Genome with differential privacy

When the Genome grows past 100+ customers, individual customer outcomes should be queryable in aggregate without ever leaving customer infrastructure. Federated learning + differential privacy on benchmark queries.

### Continuous monitoring (not quarterly testing)

Instead of testing 250 controls quarterly, monitor transactions in real-time and run controls as transactions post. Same architecture (sample → commit → dual-agent → tribunal), different cadence.

---

## Summary

| Design choice | What it enables | What it forecloses |
|---|---|---|
| Adversarial dual-agent | Insurability, hallucination resistance | Higher LLM cost per test |
| Cryptographic commitment | Tamper-evident audit trail | More engineering complexity |
| Deterministic Tribunal | Replayability, auditability | Some nuance in edge cases |
| Control Genome | Compounding moat | Requires customer base to compound |
| AI Audit Hour pricing | CFO-readable ROI | Less predictable revenue per account |
| CFO-first GTM | Bypasses auditor-incentive trap | Slower path to auditor adoption |
| Protocol framing | 10x larger addressable market | Higher bar for trust + verification |

Every choice trades off something. The set of choices is internally consistent: regulated → insurable → adversarial → deterministic adjudication → cryptographic grounding → CFO buyer → protocol vision. Pull any one out and the others wobble. That's why this design is more than the sum of its parts.
