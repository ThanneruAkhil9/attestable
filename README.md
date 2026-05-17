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
short_description: Cryptographically-attested SOX controls intelligence protocol
---

# 🛡️ Attestable — Cryptographically-Attested SOX Controls Intelligence

> **The protocol layer for SOX controls testing — adversarial dual-agent architecture, Merkle-committed evidence, cross-client benchmarking on the Control Genome, priced in AI Audit Hours.**

[![Python](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org)
[![LLM](https://img.shields.io/badge/LLM-Llama_3.3_70B_(Groq)-orange.svg)](https://groq.com)
[![Crypto](https://img.shields.io/badge/Crypto-Merkle_+_Hash_chain-purple.svg)]()
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Sister project to **[CollectIQ](https://huggingface.co/spaces/ThanneruAkhil55/collectiq)** (autonomous AR collections) and **[AP-hybrid-rag](https://github.com/ThanneruAkhil9/AP-hybrid-rag)** (Accounts Payable RAG). Together they form a complete Finance + AI portfolio covering both sides of the working capital cycle plus regulated assurance.

---

## 🎯 What This Solves

SOX controls testing is the most expensive activity in any public company's finance function. A mid-cap company tests ~250 key controls quarterly. Each test takes a senior auditor 2–4 hours of evidence gathering and judgment. At Big-4 billable rates ($200–$400/hour), that's **~$300k of audit fees per quarter, per company**.

The existing AI offerings in this space are dumb policy chatbots. They don't actually test controls; they answer questions about them.

**Attestable does the test.** And does it in a way that is:

- **Insurable** — adversarial dual agents (Prosecutor + Defender) with deterministic Tribunal adjudication; no single AI makes the call alone.
- **Cryptographically auditable** — every claim in every workpaper is grounded in a Merkle-committed evidence batch with a hash-chained log. Any tampering is mathematically detectable.
- **Benchmarkable** — every test contributes anonymized signal to the Control Genome, giving peer-comparison context unavailable from any other tool.
- **Priced like an audit** — billed in AI Audit Hours, the unit a CFO budgets in.

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                  EVIDENCE LAYER                                      │
├─────────────────────────────────────────────────────────────────────┤
│  Synthetic SOX data: 10 companies, 250 controls, 24k JEs,           │
│  400 access-log events, 120 monthly reconciliations.                │
│  Realistic deficiencies intentionally injected as ground truth.     │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────────┐
│                  SAMPLING + CRYPTO COMMITMENT                        │
├─────────────────────────────────────────────────────────────────────┤
│  • IsolationForest scores JEs for anomalies (round-dollar,          │
│    after-hours, missing approvals, SoD violations)                  │
│  • Prosecutor gets tail-weighted sample; Defender gets representative│
│  • Merkle tree built over the union; root committed to              │
│    hash-chained append-only log                                     │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌──────────────────────┐        ┌──────────────────────┐
│  🔴 PROSECUTOR        │        │  🟢 DEFENDER          │
│  Assumes deficient   │        │  Assumes effective   │
│  Hunts exceptions    │        │  Looks for compliance│
│  Cites leaf_hashes   │        │  Cites leaf_hashes   │
└──────────┬───────────┘        └──────────┬───────────┘
           ↓                                ↓
           └────────────┬───────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────────────────┐
│                  ⚖️ TRIBUNAL (deterministic)                         │
├─────────────────────────────────────────────────────────────────────┤
│  • Rule 1: high-severity finding from Prosecutor → deficient        │
│  • Rule 2: both agree → that verdict                                │
│  • Rule 3: disagree → escalate_to_human                             │
│  • Maps findings → PCAOB severity (deficiency / sig def / MW)       │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────────┐
│                  🛡️ WORKPAPER GUARDRAILS                             │
├─────────────────────────────────────────────────────────────────────┤
│  • Verify Merkle proof for every cited evidence leaf                │
│  • Block forbidden hedging ("we believe", "appears to")             │
│  • Material weakness MUST require human review                      │
│  • Block release if any guardrail fails                             │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────┐     ┌─────────────────────┐    ┌─────────────────┐
│  🧬 CONTROL GENOME   │     │  💰 AI AUDIT HOURS  │    │  👁 LANGFUSE     │
│  Anonymized graph    │     │  Cost vs Big-4 rate │    │  Per-test trace │
│  Peer benchmark      │     │  Direct ROI math    │    │  Audit-ready    │
└─────────────────────┘     └─────────────────────┘    └─────────────────┘
```

---

## 📊 What's Working Right Now

| Layer | Status | Notes |
|---|---|---|
| Synthetic data generator | ✅ Shipped | 10 companies × 25 controls × 12 months × 200 JEs/mo with injected deficiencies |
| Evidence sampler (IsolationForest) | ✅ Shipped | Tail-weighted for Prosecutor, representative for Defender |
| Merkle tree commitment | ✅ Shipped | Including hash-chained append-only log with chain-integrity verifier |
| Citation verification | ✅ Shipped | Every cited leaf_hash gets a Merkle inclusion proof |
| Prosecutor agent | ✅ Shipped | Llama 3.3 70B via Groq |
| Defender agent | ✅ Shipped | Llama 3.3 70B via Groq |
| Tribunal adjudicator | ✅ Shipped | Deterministic rubric, PCAOB-aligned severity |
| Workpaper guardrails | ✅ Shipped | Cryptographic + linguistic + structural checks |
| Control Genome (local JSON) | ✅ Shipped | Cross-archetype benchmarking, remediation playbooks |
| AI Audit Hour pricing | ✅ Shipped | Manual vs Attestable cost displayed per cycle |
| Langfuse observability | ✅ Shipped | Graceful no-op when not configured |
| Gradio UI | ✅ Shipped | Single-control + quarterly-cycle CFO dashboard |
| Neo4j Genome backend | 📝 Plug-in ready | Falls back to JSON; swap when scaling |
| zk-SNARK attestations | 📝 V2 vision | Documented in `docs/zk-architecture.md` |

---

## 🚀 Quickstart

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

# 4. Configure (free Groq key at console.groq.com)
cp .env.example .env
# Edit .env, paste your GROQ_API_KEY

# 5. Generate data + run setup (takes ~30 seconds)
python setup_all.py

# 6. Launch the demo
python app_gradio.py
```

Open http://localhost:7860

---

## 🎓 Why This Is a Different Class of Project

These are the design decisions that move Attestable from "a clever SOX automation script" to a defensible product thesis:

### 1. Adversarial dual-agent (not single autonomous verdict)

A single AI making controls verdicts is uninsurable. The Prosecutor + Defender + deterministic Tribunal pattern is what makes the system deployable in a regulated context. Insurers can underwrite "AI-assisted with human adjudication on disagreement" because the rules are written down.

### 2. Cryptographic evidence integrity (not just linguistic guardrails)

Regex catches "we believe"; it doesn't catch a tampered evidence batch. Every evidence item is hashed into a Merkle tree, every batch root is committed to a hash-chained log, every citation in a workpaper resolves via inclusion proof. Tampering is mathematically detectable. This is the same primitive used in Certificate Transparency, Sigstore, and Git.

### 3. Control Genome (not a single-tenant tool)

The graph compounds across customers. Year 1: 50 customers, a useful graph. Year 3: 500 customers, the graph is irreplaceable. This is Bloomberg's moat applied to controls testing.

### 4. CFO-first GTM (not selling to audit firms)

External auditors bill by the hour — they have negative incentive to adopt anything that reduces hours. The wedge is **quarterly 302 sub-certification readiness**, sold to the CFO. Auditors get pulled in *after* the customer is bought in.

### 5. AI Audit Hour pricing (not seat-based SaaS)

Per-seat doesn't fit. Audit hours map directly to value. Customers see ROI on a napkin: $30k via Attestable vs $300k via Big 4 manual. No value-selling theater.

### 6. Protocol vision (not "a tool")

Attestable is positioned as the trust layer for controls intelligence — other software plugs into it, regulators eventually require its attestations, auditors consume its workpapers. That's a 10x bigger market than "AI for SOX testing."

---

## 📁 Project Layout

```
attestable/
├── README.md
├── requirements.txt
├── .env.example
├── app_gradio.py                        # Live demo UI
├── setup_all.py                         # One-click data generator
├── data/
│   ├── raw/                             # Generated synthetic data
│   ├── evidence/                        # Commitment log (Merkle roots)
│   ├── genome/                          # Control Genome JSON
│   └── eval/                            # Evaluation artifacts
└── src/
    ├── data_generation/
    │   └── generate_synthetic_sox.py    # Companies, controls, JEs, access logs
    ├── crypto/
    │   └── merkle.py                    # Merkle tree + commitment log
    ├── agents/
    │   ├── llm_client.py                # Groq wrapper with dry-run fallback
    │   ├── prosecutor.py                # Adversarial agent assuming failure
    │   ├── defender.py                  # Agent assuming effectiveness
    │   └── sampler.py                   # IsolationForest tail sampler
    ├── tribunal/
    │   └── tribunal.py                  # Deterministic adjudicator
    ├── guardrails/
    │   └── workpaper_validator.py       # Crypto + linguistic guardrails
    ├── genome/
    │   └── control_genome.py            # Cross-client benchmarking graph
    ├── scoring/
    │   └── audit_hour_pricing.py        # AI Audit Hour economics
    ├── observability/
    │   └── langfuse_client.py           # Tracing wrapper
    └── pipeline.py                      # End-to-end orchestrator
```

---

## 🎤 Interview Talking Points

**The 90-second pitch:**
*"Attestable is the cryptographically-attested SOX controls intelligence protocol. Two adversarial agents — a Prosecutor that assumes the control is failing and a Defender that assumes it's effective — independently produce evidence-cited findings on a Merkle-committed evidence batch. A deterministic Tribunal step adjudicates, maps to PCAOB-aligned severity, and produces an audit-grade workpaper where every claim resolves via a cryptographic inclusion proof. Every test contributes anonymized signal to the Control Genome, the cross-client benchmark graph that compounds with adoption. Priced in AI Audit Hours: $30 vs $300 manual rate per equivalent hour of testing."*

**Why dual-agent?** Single autonomous AI verdicts are uninsurable in a SOX context. Adversarial structure makes hallucination structurally harder (each agent's claims are pressure-tested by the other). Tribunal stays deterministic so every verdict is replayable.

**Why crypto?** Linguistic guardrails answer "does the output look correct?"; cryptographic guardrails answer "is the output grounded in evidence that existed and wasn't tampered with?" For a regulated context, you need the second one.

**Why the Genome?** The product isn't the LLM — that's a commodity. The product is the cross-client graph the LLM gets to query. Each customer's tests make the next customer's tests smarter. Compounding moat.

**Why CFO not auditor?** Auditors bill by the hour. Selling efficiency to them is selling against their P&L. CFOs sign 302 sub-certifications and bear the personal liability. They have budget *and* incentive. Auditors consume the workpapers after the fact.

---

## 🛠 Stack (100% free)

| Layer | Tool | Free tier |
|---|---|---|
| LLM | Llama 3.3 70B via Groq | 14,400 req/day |
| Anomaly detection | scikit-learn IsolationForest | unlimited |
| Cryptographic commitment | Python `hashlib` + Merkle tree | unlimited |
| Graph DB (optional) | Neo4j AuraDB Free / local JSON | 200k nodes / 400k rels |
| Observability | Langfuse Cloud Hobby | 50k events/month |
| UI | Gradio | unlimited |
| Hosting | HuggingFace Spaces | free CPU, 16GB RAM |

**Total monthly cost: $0.**

---

## 📜 License

MIT — see [LICENSE](LICENSE).
