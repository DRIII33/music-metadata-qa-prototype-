# Agentic Music Metadata QA & HITL Triage Prototype

---

### **Music Content Operations AIML Program Lead:** **Daniel Rodriguez III**

### **Date:** December 23, 2026

---

A rules-first, confidence-gated music metadata quality-assurance pipeline designed to scale catalog curation safely. Deterministic Python rules catch exact schema, ISO 3901 ISRC, and rights/explicit hard-stops at zero LLM cost; an LLM triage layer handles ambiguous semantic defects; and a three-tier router reserves human-in-the-loop (HITL) review for edge cases and high-risk escalations.

> **Data disclosure:** All records in this repository are synthetic/public-seeded DDEX-inspired metadata with controlled anomaly injection. No copyrighted audio, lyrics, or proprietary platform data are used.

## Architecture

```mermaid
flowchart LR
    A[Ingest DDEX-style Batch] --> B[Normalize & Schema Check]
    B --> C[Deterministic Rules Layer]
    C --> D[Agentic LLM Triage & Confidence]
    D --> E{Confidence & Risk Router}
    E -->|">= 0.90 & 0 risk flags"| F[Tier 1: Auto-Approve]
    E -->|"0.55 - 0.89"| G[Tier 2: HITL Queue]
    E -->|"< 0.55 or Risk Flag"| H[Tier 3: Escalate]
    G --> I[Reviewer Decisions]
    H --> I
    F -->|2-5% QA Audit| I
    I --> J[Golden Eval Set & Drift Monitor]
```

## Validated Prototype Metrics

Executed end-to-end against `data/raw_catalog.csv` (1,000 tracks, 10 injected defect classes) and the stratified 150-track `data/golden_eval_set.csv` using `local-calibrated-fallback-v1` / `triage_v1.0`:

| Metric | Full Catalog (n=1,000) | Golden Set (n=150) | Release Gate | Status |
| :--- | :---: | :---: | :---: | :---: |
| Precision | 85.9% | 86.9% | — | Baseline |
| Recall | 98.4% | 97.3% | — | Strong |
| F1 Score | 91.7% | 91.8% | &ge; 85.0% | Pass |
| False Auto-Approve Rate (FAAR) | 1.41% | 3.03% | &le; 2.00% | Hold (Calibrate) |
| Risk Escalation Recall | 100.0% | 100.0% | &ge; 95.0% | Pass |
| Tier 1 Auto-Approve Rate | 49.8% | 44.0% | — | Operational |
| Tier 3 Escalation Rate | 14.0% | 21.3% | — | Conservative |
| Dual-Reviewer Kappa (n=30) | — | 0.7982 | &ge; 0.800 | Hold (SOP Clarify) |
| Est. Time Reduction (per 1k) | 68.6% | — | — | 34.3 hrs saved |
| Avg Cost per Audit | $0.66 | — | — | incl. token est. |

The release gate intentionally blocks promotion on the golden set when `FAAR` reaches `3.03%` (2 leaked defects out of 66 Tier 1 approvals: 1 `GENRE_DRIFT` and 1 `ISRC_MALFORMED`) and `Kappa` sits at `0.7982`. This demonstrates asymmetric-risk gating in practice rather than optimizing for vanity accuracy.

## Quickstart

Requires Python 3.10+ (zero mandatory third-party packages for local execution):

```bash
# 1. Generate 1,000-track catalog + 150-track stratified golden eval set
python3 data_generator.py

# 2. Run deterministic rules, triage layer, router & BigQuery exports
python3 pipeline.py

# 3. Compute evaluation metrics, confusion matrix, Kappa & ROI summary
python3 evaluator.py

# 4. Run unit & integration test suite (8 tests)
python3 -m unittest -v test_pipeline.py
```

## Repository Structure

```text
music-metadata-qa-prototype/
├── config.py                 # Thresholds, taxonomies, BigQuery config & ROI defaults
├── data_generator.py         # Seeded DDEX-style catalog + 150-track golden eval generator
├── pipeline.py               # Rules layer, LLM triage mock/hook, 3-tier router & exports
├── evaluator.py              # Precision/Recall/F1, FAAR, Kappa, confusion matrix & ROI
├── test_pipeline.py          # Unit & integration test suite (8 tests)
├── prompts/
│   └── triage_v1.0.md        # Versioned structured JSON prompt contract
├── sql/
│   ├── 01_ddl_tables.sql     # Partitioned/clustered BigQuery DDL (6 tables)
│   ├── 02_views.sql          # 5 analytics views for Looker Studio & drift monitoring
│   └── 03_adhoc_qa_queries.sql # Operational drilldowns (dup ISRCs, SLA, FAAR offenders)
├── data/                     # Generated CSV/JSONL outputs (reproducible via seed=42)
├── ARCHITECTURE.md           # System design, schema contracts, routing & kill-switch
├── Executive_Summary.md      # 1-page leadership memo & phased rollout recommendation
├── requirements.txt          # Optional packages for live LLM APIs & BigQuery
└── .gitignore
```

## Design Philosophy

1. **Rules before LLMs:** Exact syntax validation (ISO 3901 ISRC regex, territory allowlist, duplicate keys) runs deterministically to minimize latency, cost, and hallucination risk.
2. **Asymmetric Risk Routing:** A false auto-approve on an `Explicit` mismatch or rights conflict is far costlier than a false positive sent to HITL. Hard-stop risk flags bypass confidence scores and force Tier 3 escalation.
3. **Eval-Gated Prompt Versioning:** Every prediction logs `prompt_version`, `prompt_hash`, `ruleset_version`, and `model_id` so prompt changes can be regression-tested against a frozen golden set before deployment.
