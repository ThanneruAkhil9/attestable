"""
Synthetic SOX Data Generator
=============================
Generates a realistic SOX testing dataset for 10 fictional companies:
  - Customers (each with industry, size, public-co status)
  - SOX controls (250 per company, drawn from a master library of ~80 archetypes)
  - Journal entries (12 months of GL activity per company)
  - User access logs (role changes, login activity, SoD-relevant actions)
  - Bank reconciliations (monthly, per major account)
  - Approval workflows (manager sign-offs, with built-in exceptions)

The generator INTENTIONALLY injects realistic deficiencies:
  - Round-dollar journal entries
  - After-hours postings by non-finance users
  - Missing approval chains
  - Reconciliations with unresolved variances
  - Segregation-of-duties violations (same user posts + approves)

So when Attestable's agents test these controls, there ARE real exceptions to find.
"""
import json
import random
import hashlib
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Optional

from faker import Faker

fake = Faker("en_IN")
random.seed(42)
Faker.seed(42)

# ---- Configuration ----
NUM_COMPANIES = 10
CONTROLS_PER_COMPANY = 25  # for portfolio; real SOX programs have ~250
MONTHS_OF_HISTORY = 12
JE_PER_MONTH_PER_COMPANY = 200
USERS_PER_COMPANY = 15


# ---- Master control library (archetypes) ----
CONTROL_ARCHETYPES = [
    {
        "control_id_template": "FC-{}-JE-APPR",
        "name": "Journal Entry Approval — Above Threshold",
        "objective": "All journal entries above ${threshold} are independently reviewed and approved by a different individual than the preparer.",
        "frequency": "transaction",
        "type": "preventive",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "completeness",
        "evidence_types": ["journal_entry", "approval_record"],
        "test_procedure": "Sample {sample_size} JEs above ${threshold}. Verify each has an approval record from a different user than the preparer, dated on or after the JE posting date.",
        "default_sample_size": 25,
        "default_threshold": 50000,
    },
    {
        "control_id_template": "FC-{}-BANK-REC",
        "name": "Monthly Bank Reconciliation",
        "objective": "Each bank account is reconciled to the GL monthly within 5 business days of period close, with reconciling items investigated and cleared.",
        "frequency": "monthly",
        "type": "detective",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "accuracy",
        "evidence_types": ["bank_reconciliation", "ledger_extract"],
        "test_procedure": "Select {sample_size} months. Verify reconciliation completed within 5 business days, signed by preparer and reviewer, with all variances explained.",
        "default_sample_size": 3,
    },
    {
        "control_id_template": "ITGC-{}-SOD",
        "name": "Segregation of Duties — System Access",
        "objective": "No user has incompatible system roles (e.g., AP entry + payment release; vendor master maintenance + AP entry).",
        "frequency": "quarterly",
        "type": "preventive",
        "automation": "automated",
        "coso_component": "Control Activities",
        "assertion": "completeness",
        "evidence_types": ["access_log", "role_matrix"],
        "test_procedure": "Run SoD report on quarter-end snapshot. Verify zero conflicts on the defined matrix; for any exceptions, verify compensating control documented.",
        "default_sample_size": 1,
    },
    {
        "control_id_template": "FC-{}-PERIOD-CLOSE",
        "name": "Period-End Close Checklist",
        "objective": "All required close steps completed in defined sequence within {days} business days of period end.",
        "frequency": "monthly",
        "type": "detective",
        "automation": "manual",
        "coso_component": "Monitoring Activities",
        "assertion": "completeness",
        "evidence_types": ["close_checklist", "approval_record"],
        "test_procedure": "Select {sample_size} period-ends. Verify checklist signed off by Controller, all items checked, completed within {days} BD.",
        "default_sample_size": 3,
        "default_days": 5,
    },
    {
        "control_id_template": "FC-{}-MGMT-REV",
        "name": "Management Review of Financial Results",
        "objective": "CFO reviews and signs off on monthly financial package, with variance analysis on lines >5% MoM movement.",
        "frequency": "monthly",
        "type": "detective",
        "automation": "manual",
        "coso_component": "Monitoring Activities",
        "assertion": "accuracy",
        "evidence_types": ["financial_package", "variance_analysis", "approval_record"],
        "test_procedure": "Select {sample_size} months. Verify CFO sign-off, variance explanations for >5% movements documented.",
        "default_sample_size": 3,
    },
    {
        "control_id_template": "FC-{}-REVREC",
        "name": "Revenue Recognition — Contract Review",
        "objective": "New contracts above ${threshold} reviewed by Revenue team for ASC 606 compliance prior to invoicing.",
        "frequency": "transaction",
        "type": "preventive",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "valuation",
        "evidence_types": ["contract", "rev_rec_memo", "approval_record"],
        "test_procedure": "Sample {sample_size} contracts above ${threshold} from period. Verify Revenue team review documented before first invoice.",
        "default_sample_size": 15,
        "default_threshold": 100000,
    },
    {
        "control_id_template": "FC-{}-ACCESS-REV",
        "name": "Quarterly User Access Review",
        "objective": "Application owners review user access lists quarterly, terminate or modify entitlements for transfers/leavers.",
        "frequency": "quarterly",
        "type": "detective",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "completeness",
        "evidence_types": ["access_log", "approval_record"],
        "test_procedure": "Sample {sample_size} quarterly reviews. Verify sign-off by app owner; for terminated/transferred users, verify access removed within 7 days.",
        "default_sample_size": 2,
    },
    {
        "control_id_template": "FC-{}-CASH-DISB",
        "name": "Cash Disbursement Authorization",
        "objective": "All wire transfers and ACH disbursements above ${threshold} approved by two authorized signatories.",
        "frequency": "transaction",
        "type": "preventive",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "authorization",
        "evidence_types": ["disbursement_record", "approval_record"],
        "test_procedure": "Sample {sample_size} disbursements above ${threshold}. Verify two distinct approvers on the authorization record.",
        "default_sample_size": 25,
        "default_threshold": 25000,
    },
    {
        "control_id_template": "FC-{}-INV-COUNT",
        "name": "Physical Inventory Counts",
        "objective": "Physical inventory counted quarterly with variances above {variance_pct}% investigated and adjusted.",
        "frequency": "quarterly",
        "type": "detective",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "existence",
        "evidence_types": ["inventory_count", "variance_analysis"],
        "test_procedure": "Select {sample_size} quarter-end counts. Verify count completed, variances above {variance_pct}% have documented investigation.",
        "default_sample_size": 2,
        "default_variance_pct": 5,
    },
    {
        "control_id_template": "FC-{}-VENDOR-ADD",
        "name": "Vendor Master Additions",
        "objective": "New vendors added to AP master only after independent approval by Procurement, distinct from the requestor.",
        "frequency": "transaction",
        "type": "preventive",
        "automation": "manual",
        "coso_component": "Control Activities",
        "assertion": "authorization",
        "evidence_types": ["vendor_record", "approval_record"],
        "test_procedure": "Sample {sample_size} new vendor additions from period. Verify Procurement approval, distinct from requestor.",
        "default_sample_size": 25,
    },
]

INDUSTRIES = [
    "SaaS", "Manufacturing", "Healthcare", "Retail", "Financial Services",
    "Logistics", "Pharmaceutical", "Energy", "Real Estate", "Media",
]

COMPANY_SIZES = [
    ("small_cap", "Small Cap", (50, 200), (50_000_000, 200_000_000)),   # ARR range
    ("mid_cap", "Mid Cap", (500, 2000), (200_000_000, 1_000_000_000)),
    ("large_cap", "Large Cap", (5000, 20000), (1_000_000_000, 10_000_000_000)),
]


def _hash_id(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def generate_companies():
    """Generate fictional client companies."""
    companies = []
    for i in range(NUM_COMPANIES):
        size_tier = random.choice(COMPANY_SIZES)
        industry = random.choice(INDUSTRIES)
        company_name = f"{fake.company()}".replace(",", "").replace(".", "")

        company = {
            "company_id": f"CO-{i+1:03d}",
            "name": company_name,
            "industry": industry,
            "size_tier": size_tier[0],
            "size_label": size_tier[1],
            "employee_count": random.randint(*size_tier[2]),
            "annual_revenue_usd": random.randint(*size_tier[3]),
            "is_public": size_tier[0] != "small_cap" or random.random() < 0.5,
            "fiscal_year_end": "12-31",
            "incorporated_date": fake.date_between(start_date="-20y", end_date="-5y").isoformat(),
            "headquarters": fake.city(),
        }
        companies.append(company)
    return companies


def generate_users_for_company(company):
    """Generate a set of users with realistic roles for a company."""
    roles = [
        ("controller", "Controller"),
        ("ap_clerk", "AP Clerk"),
        ("ap_manager", "AP Manager"),
        ("ar_clerk", "AR Clerk"),
        ("treasury_analyst", "Treasury Analyst"),
        ("cfo", "CFO"),
        ("procurement_mgr", "Procurement Manager"),
        ("revenue_analyst", "Revenue Analyst"),
        ("it_admin", "IT Admin"),
        ("internal_auditor", "Internal Auditor"),
    ]
    users = []
    for j in range(USERS_PER_COMPANY):
        role_key, role_label = roles[j % len(roles)]
        users.append({
            "user_id": f"{company['company_id']}-U{j+1:03d}",
            "name": fake.name(),
            "email": fake.email(),
            "role_key": role_key,
            "role_label": role_label,
            "company_id": company["company_id"],
            "active": random.random() > 0.05,
            "hire_date": fake.date_between(start_date="-10y", end_date="-1y").isoformat(),
        })
    return users


def generate_controls_for_company(company):
    """Generate the SOX control matrix for a company."""
    controls = []
    archetypes = random.sample(CONTROL_ARCHETYPES, min(len(CONTROL_ARCHETYPES), CONTROLS_PER_COMPANY))

    # Pad with repeats if we need more controls than archetypes
    while len(archetypes) < CONTROLS_PER_COMPANY:
        archetypes.append(random.choice(CONTROL_ARCHETYPES))

    for idx, arch in enumerate(archetypes[:CONTROLS_PER_COMPANY]):
        control_id = arch["control_id_template"].format(company["company_id"][3:]) + f"-{idx+1:02d}"
        threshold = arch.get("default_threshold", 0)
        sample_size = arch.get("default_sample_size", 25)
        days = arch.get("default_days", 5)
        variance_pct = arch.get("default_variance_pct", 5)

        controls.append({
            "control_id": control_id,
            "company_id": company["company_id"],
            "archetype_id": arch["control_id_template"],
            "name": arch["name"],
            "objective": arch["objective"].format(threshold=threshold, days=days, variance_pct=variance_pct),
            "frequency": arch["frequency"],
            "type": arch["type"],
            "automation": arch["automation"],
            "coso_component": arch["coso_component"],
            "assertion": arch["assertion"],
            "evidence_types": arch["evidence_types"],
            "test_procedure": arch["test_procedure"].format(
                sample_size=sample_size, threshold=threshold, days=days, variance_pct=variance_pct,
            ),
            "sample_size": sample_size,
            "threshold": threshold,
            "owner_role": "controller",
            "status": "active",
        })
    return controls


def generate_journal_entries_for_company(company, users):
    """Generate JEs with INJECTED DEFICIENCIES that the agents should find."""
    journal_entries = []
    finance_users = [u for u in users if u["role_key"] in ("ap_clerk", "ap_manager", "controller", "ar_clerk")]
    non_finance_users = [u for u in users if u["role_key"] in ("it_admin", "procurement_mgr")]

    months_back = MONTHS_OF_HISTORY
    base_date = date(2026, 1, 1)

    for month_offset in range(months_back, 0, -1):
        month_start = base_date - timedelta(days=30 * month_offset)
        for je_idx in range(JE_PER_MONTH_PER_COMPANY):
            posting_date = month_start + timedelta(days=random.randint(0, 28))
            posting_time = datetime.combine(
                posting_date,
                datetime.min.time(),
            ) + timedelta(hours=random.randint(0, 23), minutes=random.randint(0, 59))

            # Inject deficiency types randomly
            deficiency_type = None
            roll = random.random()

            if roll < 0.02:
                # Round-dollar entry (suspicious)
                amount = round(random.uniform(10000, 200000), -3)
                preparer = random.choice(finance_users)
                deficiency_type = "round_dollar"
            elif roll < 0.04:
                # After-hours posting by non-finance user
                amount = random.uniform(1000, 80000)
                preparer = random.choice(non_finance_users) if non_finance_users else random.choice(finance_users)
                posting_time = posting_time.replace(hour=random.randint(22, 23))
                deficiency_type = "after_hours_nonfinance"
            elif roll < 0.06:
                # No approval record (above threshold but missing approval)
                amount = random.uniform(60000, 250000)
                preparer = random.choice(finance_users)
                deficiency_type = "missing_approval"
            elif roll < 0.07:
                # Preparer = approver (SoD violation)
                amount = random.uniform(55000, 150000)
                preparer = random.choice(finance_users)
                deficiency_type = "sod_violation_self_approval"
            else:
                amount = random.uniform(100, 100000)
                preparer = random.choice(finance_users)

            je = {
                "je_id": f"{company['company_id']}-JE-{posting_date.strftime('%Y%m')}-{je_idx+1:05d}",
                "company_id": company["company_id"],
                "posting_date": posting_date.isoformat(),
                "posting_timestamp": posting_time.isoformat(),
                "amount_usd": round(amount, 2),
                "preparer_user_id": preparer["user_id"],
                "preparer_role": preparer["role_key"],
                "account_code": f"{random.randint(1000, 5999)}",
                "description": fake.sentence(nb_words=6),
                "period": posting_date.strftime("%Y-%m"),
                "_deficiency_seed": deficiency_type,  # ground truth for evaluation
            }

            # Generate approval record
            if deficiency_type == "missing_approval":
                je["approval"] = None
            elif deficiency_type == "sod_violation_self_approval":
                je["approval"] = {
                    "approver_user_id": preparer["user_id"],
                    "approval_timestamp": (posting_time + timedelta(hours=1)).isoformat(),
                }
            else:
                if amount > 50000:
                    approver = random.choice([u for u in finance_users if u["user_id"] != preparer["user_id"]])
                    je["approval"] = {
                        "approver_user_id": approver["user_id"],
                        "approval_timestamp": (posting_time + timedelta(hours=random.randint(1, 24))).isoformat(),
                    }
                else:
                    je["approval"] = None  # not required below threshold

            journal_entries.append(je)
    return journal_entries


def generate_access_log_for_company(company, users):
    """Generate user access changes and detect SoD violations."""
    log = []
    base_date = date(2026, 1, 1)
    for _ in range(40):
        user = random.choice(users)
        log_date = base_date - timedelta(days=random.randint(0, 365))
        action = random.choice(["role_added", "role_removed", "login", "permission_grant"])

        # Inject some SoD violations
        if random.random() < 0.05:
            entry = {
                "log_id": _hash_id(company["company_id"], user["user_id"], log_date, action, "sod"),
                "company_id": company["company_id"],
                "user_id": user["user_id"],
                "timestamp": (datetime.combine(log_date, datetime.min.time())).isoformat(),
                "action": "role_added",
                "details": "AP_PAYMENT_RELEASE granted to user with existing AP_ENTRY",
                "_deficiency_seed": "sod_violation_incompatible_roles",
            }
        else:
            entry = {
                "log_id": _hash_id(company["company_id"], user["user_id"], log_date, action),
                "company_id": company["company_id"],
                "user_id": user["user_id"],
                "timestamp": (datetime.combine(log_date, datetime.min.time())).isoformat(),
                "action": action,
                "details": fake.sentence(nb_words=8),
                "_deficiency_seed": None,
            }
        log.append(entry)
    return log


def generate_reconciliations_for_company(company, users):
    """Generate monthly bank reconciliations, some with deficiencies."""
    recs = []
    controller = next((u for u in users if u["role_key"] == "controller"), users[0])

    for month_offset in range(MONTHS_OF_HISTORY, 0, -1):
        period_end = date(2026, 1, 1) - timedelta(days=30 * month_offset)
        period_end = date(period_end.year, period_end.month, 1) - timedelta(days=1)

        # Inject deficiencies
        roll = random.random()
        if roll < 0.05:
            # Reconciliation not completed within 5 BD
            days_to_complete = random.randint(8, 20)
            deficiency_type = "rec_late_completion"
            variance_unresolved = False
        elif roll < 0.10:
            # Variance not explained
            days_to_complete = random.randint(2, 5)
            deficiency_type = "rec_unresolved_variance"
            variance_unresolved = True
        else:
            days_to_complete = random.randint(1, 4)
            deficiency_type = None
            variance_unresolved = False

        rec = {
            "rec_id": f"{company['company_id']}-REC-{period_end.strftime('%Y%m')}",
            "company_id": company["company_id"],
            "account_name": "Operating Cash — Bank A",
            "period_end": period_end.isoformat(),
            "completed_date": (period_end + timedelta(days=days_to_complete)).isoformat(),
            "preparer_user_id": controller["user_id"],
            "reviewer_user_id": controller["user_id"] if deficiency_type == "rec_missing_review" else f"{company['company_id']}-U006",
            "gl_balance_usd": round(random.uniform(500_000, 5_000_000), 2),
            "bank_balance_usd": round(random.uniform(500_000, 5_000_000), 2),
            "variance_usd": round(random.uniform(0, 50_000) if variance_unresolved else random.uniform(0, 500), 2),
            "variance_explanation": None if variance_unresolved else "Outstanding deposits and timing items, all cleared next period.",
            "_deficiency_seed": deficiency_type,
        }
        recs.append(rec)
    return recs


def main():
    """Generate all synthetic data and write to data/raw/."""
    output_dir = Path(__file__).resolve().parents[2] / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Generating {NUM_COMPANIES} companies...")
    companies = generate_companies()

    print(f"[2/5] Generating users ({USERS_PER_COMPANY} per company)...")
    all_users = []
    for c in companies:
        all_users.extend(generate_users_for_company(c))

    print(f"[3/5] Generating controls ({CONTROLS_PER_COMPANY} per company)...")
    all_controls = []
    for c in companies:
        all_controls.extend(generate_controls_for_company(c))

    print(f"[4/5] Generating journal entries ({JE_PER_MONTH_PER_COMPANY}/month/co x {MONTHS_OF_HISTORY} months)...")
    all_jes = []
    for c in companies:
        company_users = [u for u in all_users if u["company_id"] == c["company_id"]]
        all_jes.extend(generate_journal_entries_for_company(c, company_users))

    print(f"[5/5] Generating access logs and reconciliations...")
    all_access = []
    all_recs = []
    for c in companies:
        company_users = [u for u in all_users if u["company_id"] == c["company_id"]]
        all_access.extend(generate_access_log_for_company(c, company_users))
        all_recs.extend(generate_reconciliations_for_company(c, company_users))

    # Write all data
    with open(output_dir / "companies.json", "w") as f:
        json.dump(companies, f, indent=2, default=str)
    with open(output_dir / "users.json", "w") as f:
        json.dump(all_users, f, indent=2, default=str)
    with open(output_dir / "controls.json", "w") as f:
        json.dump(all_controls, f, indent=2, default=str)
    with open(output_dir / "journal_entries.json", "w") as f:
        json.dump(all_jes, f, indent=2, default=str)
    with open(output_dir / "access_log.json", "w") as f:
        json.dump(all_access, f, indent=2, default=str)
    with open(output_dir / "reconciliations.json", "w") as f:
        json.dump(all_recs, f, indent=2, default=str)

    # Summary
    print()
    print("=" * 60)
    print("✅ Synthetic SOX data generated:")
    print(f"   companies:        {len(companies)}")
    print(f"   users:            {len(all_users)}")
    print(f"   controls:         {len(all_controls)}")
    print(f"   journal_entries:  {len(all_jes)}")
    print(f"   access_log:       {len(all_access)}")
    print(f"   reconciliations:  {len(all_recs)}")
    print()
    print(f"   Deficiencies injected (ground truth for eval):")
    from collections import Counter
    deficiency_counts = Counter(
        je.get("_deficiency_seed") for je in all_jes if je.get("_deficiency_seed")
    )
    for k, v in sorted(deficiency_counts.items()):
        print(f"      {k:35} {v}")
    print(f"   Data saved to: {output_dir}")
    print("=" * 60)


if __name__ == "__main__":
    main()
