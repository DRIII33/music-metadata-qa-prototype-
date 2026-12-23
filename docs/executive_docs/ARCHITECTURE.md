# Pipeline Architecture & Technical Design

---

### **Music Content Operations AIML Program Lead:** **Daniel Rodriguez III**

### **Date:** December 23, 2026

---

## 1. System Data Flow

1. **Ingestion (`raw_catalog`):** Immutable DDEX-inspired delivery records enter with `batch_id`, `record_id`, and UTC `ingested_at`. Ground-truth evaluation columns (`gt_*`) are strictly isolated from inference inputs.
2. **Normalization & Schema Contract:** Every string undergoes Unicode NFC normalization and whitespace trimming. Required identifiers (`isrc`, `territory_code`, `explicit_flag`) are validated against controlled DDEX-inspired taxonomies in `config.py`.
3. **Deterministic Rules Layer (`pipeline.py`):** Evaluates zero-cost exact checks first:
   - ISO 3901 ISRC regex: `^[A-Z]{2}[A-Z0-9]{3}\d{2}\d{5}$`
   - Batch-level duplicate ISRC detection (`COUNT(*) > 1`)
   - Territory code allowlist & missing-rights hard-stop
   - Explicit-marker vs. `Clean` flag contradiction check
   - Embedded featuring-credit regex extraction (`feat.`, `ft.`, `featuring`, `with`)
   - Controlled 15-genre taxonomy & artist baseline cross-check
   - Version suffix (`Remaster`) vs. `version_tag` conflict check
4. **Agentic LLM Triage (`prompts/triage_v1.0.md`):** Receives the normalized record plus deterministic rule flags and returns strict JSON (`predicted_anomaly_type`, `risk_flags`, `suggested_patch`, `confidence_score`, `rationale`). The repository defaults to a deterministic local fallback engine for reproducible, zero-cost execution and includes an environment-gated hook (`QA_LLM_PROVIDER=gemini|openai`) for live API runs.
5. **Confidence-Based Router:**
   - Any flag in `HARD_STOP_RISK_FLAGS` &rarr; **`TIER_3_ESCALATE`** (`P1_RISK_OR_PRIORITY`, 4h SLA)
   - `confidence_score < 0.55` &rarr; **`TIER_3_ESCALATE`**
   - `0.55 <= confidence_score < 0.90` &rarr; **`TIER_2_HITL_REVIEW`** (`P2_STANDARD_HITL`, 24h SLA)
   - `confidence_score >= 0.90` and zero risk flags &rarr; **`TIER_1_AUTO_APPROVE`** (2–5% weekly QA audit)
6. **Human Feedback Loop (`reviewer_decisions`):** Every HITL decision and QA audit sample records `decision`, `reason_code`, `review_seconds`, and `reviewer_id`.
7. **Evaluation & Regression (`golden_eval_set`, `eval_runs`):** Every prompt or ruleset change runs against the frozen 150-track golden set before promotion.

## 2. BigQuery Warehouse Schema (6 Tables)

Defined in `sql/01_ddl_tables.sql` with date partitioning and operational clustering keys:
- `raw_catalog` (partitioned by `DATE(ingested_at)`, clustered by `batch_id, label_name, primary_genre`)
- `agent_predictions` (partitioned by `DATE(predicted_at)`, clustered by `assigned_tier, prompt_version, predicted_anomaly_type`)
- `hitl_queue` (partitioned by `DATE(enqueued_at)`, clustered by `queue_status, sla_priority, assigned_tier`)
- `reviewer_decisions` (partitioned by `DATE(decided_at)`, clustered by `assigned_tier, decision, reason_code`)
- `golden_eval_set` (clustered by `eval_slice, expected_tier`)
- `eval_runs` (partitioned by `DATE(evaluated_at)`, clustered by `prompt_version, model_id`)

Analytics views in `sql/02_views.sql`:
- `vw_hitl_priority_queue`: SLA-sorted active backlog enriched with catalog context
- `vw_eval_scoreboard`: Historical golden-set metrics & automated `release_status` gate
- `vw_anomaly_error_breakdown`: Per-class recall, false-auto-approve misses, and avg confidence
- `vw_roi_impact_summary`: Batch-level manual vs. agentic+HITL hours saved
- `vw_model_drift_monitor`: Weekly override rate & confidence drift by genre

## 3. Versioning, Drift Detection & Kill-Switch

- **Traceability:** Every row in `agent_predictions` stores `model_id`, `prompt_version`, `prompt_hash` (SHA-256 prefix), and `ruleset_version`.
- **Drift Alerting:** `vw_model_drift_monitor` flags any genre or label slice where weekly reviewer override rate rises by **&gt; +10 percentage points** week-over-week or average confidence drops significantly.
- **Rollback Policy:** Toggle routing policy back to 100% `TIER_2_HITL_REVIEW` for an affected slice whenever weekly FAAR exceeds `3.0%`, any safety/rights escape occurs, or LLM JSON parsing errors exceed `5.0%`.

## 4. Validation Scope Note

- **Validated locally in Python 3.11 + SQLite:** Full dataset generation, rules engine, router, evaluation harness, unit/integration test suite (`8/8` tests passing), and equivalent SQL aggregation logic for all operational views and drilldowns.
- **BigQuery Standard SQL DDL/Views:** Audited for BigQuery-native syntax (`CREATE SCHEMA`, `JSON`, `SAFE_DIVIDE`, `COUNTIF`, `TIMESTAMP_DIFF`, `PARTITION BY`, `CLUSTER BY`, `ARRAY_AGG`). Execute directly against GCP project `driiiportfolio` with `bq query`.
