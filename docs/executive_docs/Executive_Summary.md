# Executive Summary: Scaling Music Metadata QA with Confidence-Gated Triage

---

### **Music Content Operations AIML Program Lead:** **Daniel Rodriguez III**

### **Date:** December 23, 2026

---

**Recommendation:** Pilot a rules-first, confidence-gated QA pipeline on **high-volume, low-blast-radius metadata defects** (casing/diacritic normalization, uncredited featuring extraction, and exact ISRC formatting) before expanding automation to semantic genre classification or rights/explicit workflows.

## 1. The Operational Problem
Streaming music catalogs ingest high volumes of DDEX-style deliveries containing missing or malformed ISRCs, duplicate identifier collisions, swapped artist/title fields, embedded featuring credits, genre drift, and explicit-tag conflicts. Purely manual review does not scale linearly with catalog growth, while unguarded LLM automation creates unacceptable risk of auto-approving broken metadata, rights errors, or mislabeled explicit content.

## 2. Solution Architecture & HITL Boundaries
Rather than choosing between manual QA and full autonomy, this prototype establishes **three explicit decision tiers**:
- **Tier 1 — Auto-Approve (`confidence >= 0.90`, zero risk flags):** Clears clean deliveries automatically with a 2–5% weekly QA audit sample.
- **Tier 2 — HITL Review (`0.55–0.89`):** Surfaces original vs. suggested patches, candidate evidence, and confidence scores to human reviewers (SLA: 24h standard / 4h priority).
- **Tier 3 — Escalate (`< 0.55` or any hard-stop risk flag):** Mandatory hold on duplicate ISRC collisions, explicit-flag mismatches, and invalid/missing rights territories (SLA: 4h).

## 3. Validated Prototype Results
On a seeded 1,000-track batch (`10` defect classes) and a stratified 150-track golden evaluation set:
- **Overall F1 Score:** `91.7%` full catalog (`91.8%` golden set, passing the `>= 85%` gate).
- **High-Risk Escalation Recall:** `100.0%` across explicit mismatches, territory/rights anomalies, and duplicate ISRC collisions (`0` escapes).
- **False Auto-Approve Rate (FAAR):** `1.41%` on the full catalog; `3.03%` on the balanced golden stress test (`2` leaks: 1 `GENRE_DRIFT`, 1 `ISRC_MALFORMED`), **correctly triggering the release gate hold** until calibration tightens.
- **Dual-Reviewer Calibration (Cohen’s Kappa):** `0.7982` (`n=30`), right below the `0.80` target — indicating minor SOP boundary clarification is needed before production scale-up.
- **Modeled Efficiency Impact (per 1,000 tracks):** Reduces review time from **50.0 hours** (180s/track manual baseline) to **15.71 hours** (agentic + HITL), unlocking **34.29 hours saved (68.6% reduction)** at **$0.66 avg cost/audit** (including estimated API spend).

## 4. Phased Rollout & Prioritization Matrix

| Phase | Target Defect Slice | Blast Radius | Automation Posture | Exit Gate |
| :--- | :--- | :---: | :--- | :--- |
| **Phase 1 (Days 1–30)** | ISRC syntax, casing/diacritic, featuring splits | Low | Shadow mode &rarr; Tier 1 assist | FAAR &le; 1.0%, 0 regressions |
| **Phase 2 (Days 31–60)** | Swapped artist/title, remaster/version conflicts | Medium | Tier 2 HITL queue with patch UI | Kappa &ge; 0.80, SLA &ge; 95% |
| **Phase 3 (Days 61–90)** | Genre drift, explicit/rights/dup ISRC triage | High | Assist-only + mandatory Tier 3 | 100% risk recall, FAAR = 0% on safety |

## 5. Risk Guardrails & Kill-Switch
Any weekly production slice is automatically reverted to 100% Tier 2 HITL review if:
1. Weekly random QA audit finds **FAAR &gt; 3.0%** on Tier 1 auto-approvals.
2. **Any single** `Explicit` or territory/rights escape reaches live catalog surfaces.
3. Structured JSON schema failure rate exceeds **5.0%** on live model calls.

## 6. Next-Step Ask
Approve a 30-day Phase 1 shadow-mode evaluation using historical non-sensitive catalog slices to validate measured reviewer handle times, confirm token cost ceilings, and tighten `GENRE_DRIFT` and `ISRC_MALFORMED` confidence calibration before enabling live Tier 1 auto-approval.
