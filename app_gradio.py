"""
Attestable — Gradio Live Demo
==============================
Interactive UI showing:
  - Control inventory across simulated client companies
  - Per-control adversarial dual-agent test results
  - Cryptographic evidence trail (Merkle root + citation verification)
  - Tribunal verdict + severity classification
  - Workpaper guardrail report
  - Control Genome cross-client benchmark
  - AI Audit Hour pricing comparison
"""
import os
import sys
import time
import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gradio as gr
import pandas as pd
from dotenv import load_dotenv
load_dotenv()

# ---- Lazy load pipeline once ----
print("Loading Attestable pipeline...")
from src.pipeline import AttestablePipeline

# Auto-run setup if data missing
if not (Path("data/raw/controls.json").exists() and Path("data/raw/journal_entries.json").exists()):
    print("First run — generating synthetic data...")
    from setup_all import main as setup_main
    setup_main()

pipe = AttestablePipeline()
print("✅ Pipeline ready")

BACKEND = "Groq (Llama 3.3 70B)" if os.getenv("GROQ_API_KEY") and not os.getenv("GROQ_API_KEY", "").startswith("gsk_your") else "Dry-run (no LLM)"


# ---- Verdict display helpers ----
VERDICT_DISPLAY = {
    "effective": ("✅", "Effective", "#10b981"),
    "deficient": ("❌", "Deficient", "#ef4444"),
    "escalate_to_human": ("⚠️", "Escalate to Human", "#f59e0b"),
    "inconclusive": ("❓", "Inconclusive", "#6b7280"),
}

SEVERITY_DISPLAY = {
    "none": ("—", "#6b7280"),
    "deficiency": ("Deficiency", "#f59e0b"),
    "significant_deficiency": ("Significant Deficiency", "#f97316"),
    "material_weakness": ("MATERIAL WEAKNESS", "#dc2626"),
}


def build_control_inventory() -> pd.DataFrame:
    rows = []
    for c in pipe.controls[:50]:
        company = pipe._company_lookup[c["company_id"]]
        rows.append({
            "Control ID": c["control_id"],
            "Company": company["name"][:30],
            "Industry": company["industry"],
            "Name": c["name"][:35],
            "Frequency": c["frequency"],
            "Type": c["type"],
            "Assertion": c["assertion"],
        })
    return pd.DataFrame(rows)


def test_one_control(control_id: str):
    """Run the pipeline on a single control and format outputs."""
    if not control_id or not control_id.strip():
        return "Please enter or pick a control ID.", "", "", "", "", ""

    control_id = control_id.strip()
    try:
        result = pipe.test_control(control_id)
    except ValueError as e:
        return f"❌ {e}", "", "", "", "", ""

    # ---- Summary card ----
    v_icon, v_label, v_color = VERDICT_DISPLAY.get(
        result.tribunal["verdict"], ("•", result.tribunal["verdict"], "#6b7280")
    )
    s_label, s_color = SEVERITY_DISPLAY.get(
        result.tribunal["severity"], (result.tribunal["severity"], "#6b7280")
    )

    summary_md = f"""
## {v_icon} Tribunal Verdict: **{v_label}**

<span style='background:{s_color}; color:white; padding:4px 10px; border-radius:4px; font-weight:600'>{s_label}</span>

| Field | Value |
|---|---|
| Control | `{result.control['control_id']}` — {result.control['name']} |
| Company | **{result.company['name']}** ({result.company['industry']}, {result.company['size_label']}) |
| Objective | {result.control['objective']} |
| Assertion | {result.control['assertion'].title()} |
| Frequency | {result.control['frequency'].title()} |
| Sample size | {result.sample_size} evidence items |
| **Merkle root** | `{result.evidence_merkle_root[:32]}...` |
| Tribunal confidence | {result.tribunal['confidence']:.0%} |
| Requires human review | {'**YES**' if result.tribunal['requires_human_review'] else 'No'} |
| Test elapsed | {result.elapsed_seconds:.2f}s |
"""

    # ---- Agents side-by-side ----
    p_findings = result.prosecutor.get("findings", [])
    d_findings = result.defender.get("findings", [])

    agents_md = f"""
### 🔴 Prosecutor (assumes deficient) — Verdict: **{result.prosecutor['overall_verdict']}**
*Confidence: {result.prosecutor['confidence']:.0%}*

> {result.prosecutor.get('reasoning', '(no reasoning)')}

**Findings ({len(p_findings)}):**
"""
    if p_findings:
        for f in p_findings[:10]:
            sev_emoji = {"high": "🔴", "medium": "🟠", "low": "🟡"}.get(f["severity"], "•")
            agents_md += f"\n- {sev_emoji} **[{f['severity'].upper()}]** {f['description']}"
            if f.get('evidence_leaf_hashes'):
                agents_md += f"\n  - Cited: `{f['evidence_leaf_hashes'][0][:12]}...`"
    else:
        agents_md += "\n_No findings raised._"

    agents_md += f"""

### 🟢 Defender (assumes effective) — Verdict: **{result.defender['overall_verdict']}**
*Confidence: {result.defender['confidence']:.0%}*

> {result.defender.get('reasoning', '(no reasoning)')}

**Findings ({len(d_findings)}):**
"""
    if d_findings:
        for f in d_findings[:10]:
            agents_md += f"\n- ✓ {f['description']}"
    else:
        agents_md += "\n_No compliance findings recorded._"

    # ---- Tribunal reasoning ----
    tribunal_md = f"""
### ⚖️ Tribunal Adjudication

**Decision rule:** {'Both agents agreed' if result.tribunal['agreement'] else '**Agents disagreed — escalated**'}

> {result.tribunal['reasoning']}

| Counts | |
|---|---|
| High-severity findings | {result.tribunal['high_severity_findings_count']} |
| Medium-severity findings | {result.tribunal['medium_severity_findings_count']} |
"""

    # ---- Guardrails + crypto ----
    gr_rep = result.guardrail_report
    guard_md = f"""
### 🛡 Workpaper Guardrails

{gr_rep.get('issues', []) and '⚠️ Issues found' or '✅ All guardrail checks passed'}

- **Cryptographic citations verified:** {gr_rep['citation_count_verified']} / {gr_rep['citation_count_verified'] + gr_rep['citation_count_failed']}
- **Linguistic / structural issues:** {sum(1 for i in gr_rep['issues'] if i.get('category') != 'invalid_citation')}
- **Releasable:** {'✅ YES' if gr_rep['is_releasable'] else '❌ BLOCKED'}

**Evidence batch ID:** `{result.evidence_batch_id}`
**Merkle root committed to log:** `{result.evidence_merkle_root[:32]}...`
"""
    if gr_rep["issues"]:
        guard_md += "\n**Issues:**\n"
        for i in gr_rep["issues"][:5]:
            emoji = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}.get(i["severity"], "•")
            guard_md += f"\n- {emoji} **{i['category']}**: {i['detail']}"

    # ---- Pricing card ----
    p = result.pricing
    pricing_md = f"""
### 💰 AI Audit Hour Pricing

| Metric | Value |
|---|---:|
| AI Audit Hours consumed | **{p['ai_audit_hours_consumed']}** |
| Cost via Attestable | **${p['attestable_cost_usd']:,.2f}** |
| Cost if done manually (Big-4 rate) | ${p['manual_audit_cost_usd']:,.2f} |
| **Savings** | **${p['savings_usd']:,.2f} ({p['savings_pct']}%)** |
| Audit rate assumed | ${p['audit_rate_usd_per_hour']}/hr |
| Attestable rate | ${p['attestable_rate_usd_per_hour']}/hr |
"""

    # ---- Genome benchmark ----
    bench = result.genome_benchmark or {}
    genome_md = f"""
### 🧬 Control Genome Benchmark

**Archetype:** `{bench.get('archetype_id', '—')}`

| Metric | All tests | Peer-filtered |
|---|---:|---:|
| Sample size | {bench.get('total_tests', 0)} | {bench.get('peer_total_tests', 0)} |
| Deficient rate | {(bench.get('deficient_rate') or 0)*100:.1f}% | {(bench.get('peer_deficient_rate') or 0)*100:.1f}% |
| Material weakness rate | {(bench.get('material_weakness_rate') or 0)*100:.1f}% | — |

*Peer filter: {bench.get('peer_filter_industry') or 'any industry'} / {bench.get('peer_filter_size') or 'any size'}*

> The Genome grows with every customer's tests — over time, this benchmark
> tells your CFO whether your control failures are typical, better-than-peer,
> or a red flag for the audit committee.
"""

    return summary_md, agents_md, tribunal_md, guard_md, pricing_md, genome_md


def test_quarterly_cycle(company_id: str, num_controls: int):
    """Test multiple controls for a company and produce a CFO-style summary."""
    company_id = company_id.strip()
    if not company_id:
        return "Please pick a company.", None, ""

    t0 = time.time()
    results = pipe.test_controls_for_company(company_id, max_controls=int(num_controls))
    elapsed = int(time.time() - t0)

    if not results:
        return f"No results for {company_id}", None, ""

    company = results[0].company

    # Aggregate
    by_verdict = defaultdict(int)
    by_severity = defaultdict(int)
    total_hours = 0
    total_manual = 0
    total_attestable = 0
    material_weaknesses = []
    for r in results:
        by_verdict[r.tribunal["verdict"]] += 1
        by_severity[r.tribunal["severity"]] += 1
        total_hours += r.pricing["ai_audit_hours_consumed"]
        total_manual += r.pricing["manual_audit_cost_usd"]
        total_attestable += r.pricing["attestable_cost_usd"]
        if r.tribunal["severity"] == "material_weakness":
            material_weaknesses.append(r.control["control_id"])

    savings = total_manual - total_attestable

    summary_md = f"""
## 📊 Quarterly Controls Cycle — {company['name']}

**Industry:** {company['industry']}  |  **Size:** {company['size_label']}  |  **Tested:** {len(results)} controls in {elapsed}s

### 📋 CFO 302 Readiness

"""

    if material_weaknesses:
        summary_md += f"⛔ **{len(material_weaknesses)} MATERIAL WEAKNESS(ES) IDENTIFIED**\n\n"
        summary_md += f"Section 302 sub-certification should NOT be signed until these are remediated:\n\n"
        for cid in material_weaknesses:
            summary_md += f"- `{cid}`\n"
    elif by_severity.get("significant_deficiency", 0) > 0:
        summary_md += f"⚠️ **{by_severity['significant_deficiency']} significant deficiencies found** — audit committee notification recommended.\n\n"
    else:
        summary_md += f"✅ **No material weaknesses detected** — 302 sub-cert defensible based on this cycle.\n\n"

    summary_md += "### Verdict Breakdown\n\n"
    for v, n in sorted(by_verdict.items(), key=lambda x: -x[1]):
        icon, label, _ = VERDICT_DISPLAY.get(v, ("•", v, ""))
        summary_md += f"- {icon} **{label}**: {n}\n"

    summary_md += f"""

### 💰 Cost Comparison

| Metric | Value |
|---|---:|
| Total AI Audit Hours consumed | **{total_hours:.1f}** |
| Manual cost @ $300/hr | **${total_manual:,.0f}** |
| Attestable cost @ $30/hr | **${total_attestable:,.0f}** |
| **Savings this cycle** | **${savings:,.0f}** |
| Annualized savings (4 quarters) | **${savings * 4:,.0f}** |
"""

    # Detail table
    detail_rows = []
    for r in results:
        v_icon, v_label, _ = VERDICT_DISPLAY.get(r.tribunal["verdict"], ("•", r.tribunal["verdict"], ""))
        s_label, _ = SEVERITY_DISPLAY.get(r.tribunal["severity"], (r.tribunal["severity"], ""))
        detail_rows.append({
            "Control": r.control["control_id"],
            "Name": r.control["name"][:35],
            "Verdict": f"{v_icon} {v_label}",
            "Severity": s_label,
            "Findings": len(r.prosecutor.get("findings", [])),
            "Citations Verified": r.guardrail_report.get("citation_count_verified", 0),
            "Cost ($)": f"${r.pricing['attestable_cost_usd']:.0f}",
        })
    detail_df = pd.DataFrame(detail_rows)

    return summary_md, detail_df, ""


# =============================================================================
# UI
# =============================================================================

CSS = """
.gradio-container { max-width: 1400px !important }
footer { display: none !important }
"""

INTRO = f"""
# 🛡️ Attestable — Cryptographically-Attested SOX Controls Intelligence

> Adversarial dual-agent SOX controls testing with Merkle-committed evidence
> and cross-client benchmarking on the Control Genome.

**LLM:** {BACKEND}  |  **Cost:** $0  |  **Code:** [github.com/ThanneruAkhil9/attestable](https://github.com/ThanneruAkhil9)

*Sister project to [CollectIQ](https://huggingface.co/spaces/ThanneruAkhil55/collectiq) and [AP-hybrid-rag](https://github.com/ThanneruAkhil9/AP-hybrid-rag) — a complete Finance + AI portfolio.*
"""

with gr.Blocks(title="Attestable — SOX Controls Intelligence",
               theme=gr.themes.Soft(),
               css=CSS) as demo:
    gr.Markdown(INTRO)

    with gr.Tabs():
        # ============= Tab 1: Single control test =============
        with gr.Tab("🔬 Test a Single Control"):
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### Pick or type a control ID")
                    control_input = gr.Textbox(
                        label="Control ID",
                        placeholder="e.g., FC-001-JE-APPR-01",
                        value="FC-001-JE-APPR-01" if any(c["control_id"] == "FC-001-JE-APPR-01" for c in pipe.controls) else (pipe.controls[0]["control_id"] if pipe.controls else "")
                    )
                    test_btn = gr.Button("⚖️ Run Adversarial Test", variant="primary", size="lg")
                    gr.Markdown("### Control inventory (first 50)")
                    inv_df = gr.Dataframe(value=build_control_inventory(), interactive=False, wrap=True)
                with gr.Column(scale=2):
                    summary_out = gr.Markdown()
                    agents_out = gr.Markdown()
                    tribunal_out = gr.Markdown()
                    guard_out = gr.Markdown()
                    pricing_out = gr.Markdown()
                    genome_out = gr.Markdown()

            test_btn.click(
                test_one_control,
                inputs=[control_input],
                outputs=[summary_out, agents_out, tribunal_out, guard_out, pricing_out, genome_out],
            )

        # ============= Tab 2: Quarterly cycle (CFO view) =============
        with gr.Tab("📊 Quarterly 302 Cycle"):
            gr.Markdown(
                "### Simulate a quarterly SOX testing cycle\n"
                "Pick a company and number of controls to test. The system tests each one through the\n"
                "full pipeline (sample → commit → dual agent → tribunal → guardrails) and produces a\n"
                "**302 sub-certification readiness** dashboard for the CFO."
            )
            with gr.Row():
                company_input = gr.Dropdown(
                    choices=[(f"{c['company_id']} — {c['name']} ({c['industry']})", c['company_id']) for c in pipe.companies],
                    label="Company",
                    value=pipe.companies[0]["company_id"] if pipe.companies else None,
                )
                n_controls = gr.Slider(1, 10, value=3, step=1, label="Number of controls to test")
                cycle_btn = gr.Button("▶️ Run Cycle", variant="primary", size="lg")
            cycle_summary = gr.Markdown()
            cycle_detail = gr.Dataframe(label="Per-control results", interactive=False, wrap=True)
            cycle_btn.click(
                test_quarterly_cycle,
                inputs=[company_input, n_controls],
                outputs=[cycle_summary, cycle_detail, gr.State()],
            )

        # ============= Tab 3: About =============
        with gr.Tab("ℹ️ Architecture"):
            gr.Markdown(f"""
### How it works

1. **Synthetic SOX dataset** — 10 fictional companies, 250 controls, 24k journal entries,
   400 access-log events, 120 monthly reconciliations. Realistic deficiencies are
   intentionally injected as ground truth for evaluation.

2. **Evidence sampling** — Isolation Forest identifies suspicious journal entries
   for the Prosecutor (tail sampling); the Defender gets a representative random
   sample. Same control, two different lenses.

3. **Cryptographic commitment** — Every evidence batch is hashed into a Merkle tree;
   the root is committed to an append-only, hash-chained log. Any later citation
   must produce a valid Merkle proof — guaranteeing the workpaper is grounded in
   evidence that existed at test time, untampered.

4. **Adversarial dual-agent** — Llama 3.3 70B (via Groq) runs as two separate
   agents:
   - **Prosecutor** assumes the control is failing; hunts for exceptions
   - **Defender** assumes the control is effective; looks for compliance evidence
   Each produces evidence-cited findings.

5. **Tribunal adjudicator** — Deterministic rubric (not another LLM) compares the
   two agents' verdicts. Maps finding counts and severities to PCAOB-aligned
   classifications: deficiency / significant deficiency / material weakness. On
   disagreement, escalates to a human reviewer with both sides of the argument.

6. **Workpaper guardrails** — Verify every cited evidence hash, block forbidden
   "hedging" language (auditors must be definitive), require human review for
   material weaknesses.

7. **Control Genome** — Anonymized cross-client graph: archetype × industry × size →
   failure rates and remediation playbooks. Peer benchmarking compounds as more
   customers test through Attestable.

8. **AI Audit Hour pricing** — Every test cycle priced in the unit a CFO budgets in:
   billable audit hours. Direct ROI math, no value-selling theater.

### Stack (100% free)

| Layer | Tool |
|---|---|
| LLM | Llama 3.3 70B via Groq free tier |
| Anomaly detection | scikit-learn IsolationForest |
| Cryptographic commitment | Custom Merkle tree (Python `hashlib`) |
| Graph DB | Neo4j AuraDB Free (optional) / local JSON |
| Observability | Langfuse Cloud Hobby |
| UI | Gradio |
| Hosting | HuggingFace Spaces |

**Total monthly cost: $0.**

### What's V2 (vision-level)

- **zk-SNARK attestations** over the Merkle commitments — prove inclusion without
  revealing data. Critical for cross-jurisdictional audits with data residency
  restrictions.
- **Real ERP connectors** — SAP, Oracle, NetSuite evidence pulls
- **Multi-tenant Genome scaling** — federated graph + differential privacy on
  benchmark queries
- **Continuous monitoring** — instead of quarterly testing, real-time control
  monitoring as transactions post.

See `docs/ARCHITECTURE.md` and `docs/zk-architecture.md` for the full vision.
""")

if __name__ == "__main__":
    demo.queue(max_size=10).launch(
        server_name="0.0.0.0",
        server_port=7860,
    )
