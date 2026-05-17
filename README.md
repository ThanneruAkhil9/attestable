---
title: Attestable
emoji: 🛡️
colorFrom: indigo
colorTo: purple
sdk: gradio
sdk_version: 5.0.0
app_file: app_gradio.py
pinned: false
license: mit
short_description: Cryptographically-attested SOX controls testing with dual-agent adjudication
---

# Attestable

**An adversarial dual-agent system for SOX controls testing, with Merkle-committed evidence and cross-client benchmarking.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![LLM](https://img.shields.io/badge/LLM-Llama_3.3_70B-FF6B35)](https://groq.com)
[![Gradio](https://img.shields.io/badge/UI-Gradio_5-orange)](https://gradio.app)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![HF Space](https://img.shields.io/badge/🤗-Live_Demo-yellow)](https://huggingface.co/spaces/ThanneruAkhil55/attestable)

---

## Overview

Public-company finance teams test ~250 internal controls each quarter to support Sarbanes-Oxley Section 302/404 certifications. Each test requires evidence gathering, judgment, and documentation — at Big-4 billable rates, this is one of the most expensive recurring activities in the finance function.

Attestable automates the testing layer while preserving the auditability required for regulated assurance. The design draws three principles from production audit practice:

1. **No single agent issues a final verdict.** Two independent LLM agents — a Prosecutor and a Defender — analyze the same evidence from opposing priors. A deterministic Tribunal step adjudicates between them. Material weaknesses always escalate to a human reviewer.

2. **Every claim is cryptographically grounded.** Evidence batches are committed via Merkle trees to a hash-chained append-only log. Each agent finding cites a specific evidence leaf hash that the guardrail layer verifies before release.

3. **The benchmark compounds across customers.** Anonymized test outcomes feed a Control Genome graph, enabling peer-comparative reporting (failure rates by industry, size, archetype) that no single-tenant tool can replicate.

This repository is a working portfolio implementation. The synthetic dataset includes 10 companies, 250 controls, 24,000 journal entries, and ~1,700 intentionally injected deficiencies as ground truth.

---

## Architecture

```
                        ┌─────────────────────────┐
                        │   Synthetic SOX Dataset │
                        │  10 cos / 250 controls  │
                        │  24k JEs / 1.7k defects │
                        └────────────┬────────────┘
                                     │
                                     ▼
              ┌─────────────────────────────────────────┐
              │   Sampler (Isolation Forest)            │
              │   Tail-weighted for Prosecutor          │
              │   Representative for Defender           │
              └────────────┬──────────────┬─────────────┘
                           │              │
                           ▼              ▼
              ┌─────────────────────────────────────────┐
              │   Cryptographic Commitment              │
              │   Merkle tree → root → hash-chained log │
              └────────────┬──────────────┬─────────────┘
                           │              │
                ┌──────────▼──┐      ┌────▼──────────┐
                │ Prosecutor   │      │ Defender      │
                │ (deficient)  │      │ (effective)   │
                │ Cites leaves │      │ Cites leaves  │
                └──────────┬──┘      └────┬──────────┘
                           │              │
                           └──────┬───────┘
                                  ▼
              ┌─────────────────────────────────────────┐
              │   Tribunal (deterministic rubric)       │
              │   PCAOB severity classification         │
              │   Escalates on disagreement             │
              └────────────────┬────────────────────────┘
                               ▼
              ┌─────────────────────────────────────────┐
              │   Workpaper Guardrails                  │
              │   Verify every cited leaf via Merkle    │
              │   Block forbidden hedging language      │
              │   Material weakness → human review      │
              └────────────────┬────────────────────────┘
                               ▼
              ┌──────────────────────────────────────────┐
              │ Output: cryptographically-attested        │
              │         workpaper + Genome benchmark      │
              │         + AI Audit Hour pricing           │
              └──────────────────────────────────────────┘
```

---

## Demo Results

A single control test on `FC-001-REVREC-01` (Revenue Recognition — Contract Review) produces:

| Metric | Value |
|---|---|
| Tribunal verdict | Deficient — Material Weakness |
| Prosecutor findings | 3 high-severity, 8 medium-severity |
| Defender verdict | Effective (disagreement → escalated) |
| Tribunal confidence | 90% |
| Cryptographic citations verified | 20 / 20 |
| Workpaper releasable | Yes (with human review flag) |
| Test elapsed | 39.7 seconds |
| Cost via Attestable | $150 |
| Cost if manual (Big-4 rate) | $1,500 |

Across a 3-control quarterly cycle for a single company:
- 1 Material Weakness, 2 Significant Deficiencies identified
- 21 cryptographic citations verified across all findings
- 90% cost reduction vs equivalent manual testing
- Annualized savings projected at $10,800 per company

The Control Genome benchmark reports a 60% deficient rate for `FC-{}-REVREC` archetype across peer Manufacturing companies — a comparator unavailable from single-tenant tools.

---

## Why these design choices

### Adversarial dual-agent, not single-agent verdicts

A single autonomous AI verdict on a SOX control is not insurable. CFOs sign 302 sub-certifications under personal liability (Sarbanes-Oxley Section 906 — criminal penalties up to $5M and 20 years). No D&O policy will cover a black-box AI making the call.

The Prosecutor/Defender pattern pressure-tests each verdict from opposing priors. Deterministic Tribunal adjudication keeps the decision rules auditable and replayable. Material weaknesses always require human review. This is the same structural pattern used in medical AI workflows where radiologists and AI co-sign findings.

### Cryptographic commitment, not just linguistic guardrails

Regex-based guardrails catch hedging language ("we believe", "appears to") but cannot detect tampered evidence. Merkle tree commitments answer a different question: *was the evidence cited in this workpaper the same evidence the system actually tested?*

A common PCAOB inspection finding against external audit firms is *"could not demonstrate the evidence reviewed at test time was the same as in the workpaper."* Cryptographic citation resolves this by construction.

### Deterministic Tribunal, not LLM-as-judge

A third LLM judging the first two creates compounding hallucination risk and produces decisions that cannot be perfectly replayed (model versions, hardware, serving infra all vary). A small set of rules in Python is fully reproducible — every Tribunal decision can be replayed from the two agent outputs.

### Control Genome, not single-tenant data

Without cross-customer compounding, any competitor with the same LLM can clone the product in a quarter. The Genome contributes peer benchmarks ("your JE-approval control fails 4%; peers fail 1.2%") that strengthen with each customer onboarded. This is Bloomberg's data-network moat applied to controls testing.

### AI Audit Hour pricing, not seat-based SaaS

Value is per-control-tested, not per-user. AI Audit Hours map directly to a unit CFOs already budget in. ROI calculation fits on a napkin: $30/hr Attestable vs $300/hr Big-4 equivalent. Consumption pricing aligns revenue with realized value.

---

## Quick start

```bash
# 1. Clone
git clone https://github.com/ThanneruAkhil9/attestable.git
cd attestable

# 2. Virtual environment
python -m venv .venv
source .venv/bin/activate          # macOS/Linux
.venv\Scripts\Activate.ps1         # Windows PowerShell

# 3. Install
pip install -r requirements.txt

# 4. Configure (free Groq key at https://console.groq.com)
cp .env.example .env
# Edit .env, paste your GROQ_API_KEY

# 5. Generate synthetic data
python setup_all.py

# 6. Launch the demo
python app_gradio.py
# Open http://127.0.0.1:7860
```

---

## Project structure

```
attestable/
├── app_gradio.py                       # Gradio UI (single-control + quarterly-cycle views)
├── setup_all.py                        # One-click synthetic data generator
├── requirements.txt
├── .env.example
├── README.md
├── LICENSE
├── docs/
│   └── ARCHITECTURE.md                 # Design deep-dive
├── data/
│   ├── raw/                            # Generated synthetic data
│   ├── evidence/                       # Commitment log (Merkle roots)
│   ├── genome/                         # Control Genome graph
│   └── eval/                           # Evaluation artifacts
└── src/
    ├── data_generation/
    │   └── generate_synthetic_sox.py   # Companies, controls, JEs, access logs
    ├── crypto/
    │   └── merkle.py                   # Merkle tree + hash-chained log
    ├── agents/
    │   ├── llm_client.py               # Groq wrapper
    │   ├── prosecutor.py               # Adversarial agent
    │   ├── defender.py                 # Compliance-prior agent
    │   └── sampler.py                  # Isolation Forest tail sampler
    ├── tribunal/
    │   └── tribunal.py                 # Deterministic adjudicator
    ├── guardrails/
    │   └── workpaper_validator.py      # Crypto + linguistic checks
    ├── genome/
    │   └── control_genome.py           # Cross-client benchmarking
    ├── scoring/
    │   └── audit_hour_pricing.py       # AI Audit Hour economics
    ├── observability/
    │   └── langfuse_client.py          # Tracing (no-op if not configured)
    └── pipeline.py                     # End-to-end orchestrator
```

---

## Technology stack

| Layer | Technology | Notes |
|---|---|---|
| Foundation model | Llama 3.3 70B via Groq | Free tier — 100K daily tokens |
| Anomaly detection | scikit-learn (Isolation Forest) | For tail-weighted sampling |
| Cryptographic commitment | SHA-256 Merkle tree (Python `hashlib`) | Same primitives as Certificate Transparency, Sigstore, Git |
| Graph store | Local JSON / Neo4j AuraDB | Genome backend is pluggable |
| Observability | Langfuse Cloud Hobby | Optional — graceful no-op when not configured |
| UI | Gradio 5 | |
| Hosting | HuggingFace Spaces | Free CPU, 16GB RAM |

Total monthly infrastructure cost: $0.

---

## What's implemented vs. what's roadmap

### Implemented in this repository

- Synthetic SOX dataset generator with realistic injected deficiencies
- Isolation Forest tail-weighted sampling for adversarial evidence selection
- Merkle tree commitments with hash-chained append-only log
- Prosecutor and Defender LLM agents (Llama 3.3 70B via Groq)
- Deterministic Tribunal with PCAOB severity classification
- Workpaper guardrails (cryptographic + linguistic + structural)
- Control Genome with cross-archetype benchmarking and remediation playbooks
- AI Audit Hour pricing model
- Langfuse observability integration
- Gradio UI with single-control and quarterly-cycle views

### Roadmap (documented, not implemented)

- zk-SNARK attestations over Merkle proofs (data-residency-friendly verification)
- ERP connectors (SAP, Oracle, NetSuite, Workday)
- Federated Genome with differential privacy on benchmark queries
- Continuous control monitoring (real-time vs. quarterly cycle)
- Neo4j-backed Genome at multi-tenant scale

See `docs/ARCHITECTURE.md` for the rationale behind each design decision.

---

## Related projects

This is the third project in a Finance + AI portfolio covering both sides of the working capital cycle and regulated assurance:

- **[AP-hybrid-rag](https://github.com/ThanneruAkhil9/AP-hybrid-rag)** — Hybrid retrieval system for Accounts Payable policy QA
- **[CollectIQ](https://github.com/ThanneruAkhil9/collectIQ)** — Autonomous Accounts Receivable collections agent ([live demo](https://huggingface.co/spaces/ThanneruAkhil55/collectiq))
- **Attestable** — Cryptographically-attested SOX controls testing (this repo)

---

## License

MIT — see [LICENSE](LICENSE).

---

## Author

**Akhil Thanneru**
[GitHub](https://github.com/ThanneruAkhil9) · [HuggingFace](https://huggingface.co/ThanneruAkhil55) · [LinkedIn](https://www.linkedin.com/in/thanneru-akhil-2843ab146/)