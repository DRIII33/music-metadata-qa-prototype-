-- ============================================================================
-- 01_ddl_tables.sql
-- BigQuery Standard SQL DDL for the Music Metadata QA & HITL Triage Prototype
-- Project/Dataset: `driiiportfolio.music_metadata_qa`
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS `driiiportfolio.music_metadata_qa`
OPTIONS (
  location = 'US',
  description = 'DDEX-inspired music metadata QA pipeline, HITL review queues, and evaluation history.'
);

-- 1. Raw Catalog (Immutable ingested delivery records)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.raw_catalog` (
  batch_id           STRING    NOT NULL OPTIONS(description="Unique delivery batch identifier"),
  record_id          STRING    NOT NULL OPTIONS(description="Primary track record key"),
  ingested_at        TIMESTAMP NOT NULL OPTIONS(description="UTC ingestion timestamp"),
  source_type        STRING    OPTIONS(description="Seed source (public_seeded or public_hybrid_seed)"),
  isrc               STRING    OPTIONS(description="ISO 3901 12-char recording identifier"),
  upc_ean            STRING    OPTIONS(description="Album/release barcode"),
  track_title        STRING    OPTIONS(description="Raw delivered track title"),
  primary_artist     STRING    OPTIONS(description="Raw delivered primary artist"),
  featured_artists   STRING    OPTIONS(description="Structured featured contributor(s)"),
  album_title        STRING    OPTIONS(description="Album or single release title"),
  release_date       DATE      OPTIONS(description="Scheduled/original release date"),
  duration_ms        INT64     OPTIONS(description="Track duration in milliseconds"),
  primary_genre      STRING    OPTIONS(description="Delivered primary genre"),
  explicit_flag      STRING    OPTIONS(description="Explicit or Clean advisory status"),
  territory_code     STRING    OPTIONS(description="ISO-3166 alpha-2 or WW rights territory"),
  label_name         STRING    OPTIONS(description="Delivering record label or distributor"),
  version_tag        STRING    OPTIONS(description="Original, Radio Edit, Remaster, Live, etc."),
  gt_anomaly_type    STRING    OPTIONS(description="Synthetic/golden ground-truth defect class (eval only)"),
  gt_is_defective    BOOL      OPTIONS(description="Ground-truth binary defect indicator (eval only)"),
  gt_expected_tier   STRING    OPTIONS(description="Ground-truth target routing tier (eval only)"),
  gt_notes           STRING    OPTIONS(description="Ground-truth annotation notes")
)
PARTITION BY DATE(ingested_at)
CLUSTER BY batch_id, label_name, primary_genre;

-- 2. Agent Predictions (Rules + LLM structured triage outputs)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.agent_predictions` (
  prediction_id          STRING    NOT NULL OPTIONS(description="Unique prediction event key"),
  batch_id               STRING    NOT NULL,
  record_id              STRING    NOT NULL,
  predicted_at           TIMESTAMP NOT NULL,
  model_id               STRING    NOT NULL OPTIONS(description="Model or mock engine identifier"),
  prompt_version         STRING    NOT NULL OPTIONS(description="Git-versioned prompt tag"),
  prompt_hash            STRING    NOT NULL OPTIONS(description="SHA-256 prefix of prompt contract"),
  ruleset_version        STRING    NOT NULL OPTIONS(description="Deterministic ruleset version"),
  predicted_anomaly_type STRING    NOT NULL,
  rule_flags_json        JSON      OPTIONS(description="Array of deterministic rule flags"),
  risk_flags_json        JSON      OPTIONS(description="Array of hard-stop risk flags"),
  suggested_patch_json   JSON      OPTIONS(description="Proposed field-level metadata corrections"),
  confidence_score       FLOAT64   NOT NULL OPTIONS(description="Calibrated confidence [0.0, 1.0]"),
  assigned_tier          STRING    NOT NULL OPTIONS(description="TIER_1_AUTO_APPROVE | TIER_2_HITL_REVIEW | TIER_3_ESCALATE"),
  sla_priority           STRING    NOT NULL OPTIONS(description="AUTO | P1_RISK_OR_PRIORITY | P2_STANDARD_HITL"),
  rationale              STRING    OPTIONS(description="Short plain-language routing rationale"),
  latency_ms             INT64     OPTIONS(description="End-to-end triage latency in ms"),
  estimated_cost_usd     FLOAT64   OPTIONS(description="Estimated API token cost in USD")
)
PARTITION BY DATE(predicted_at)
CLUSTER BY assigned_tier, prompt_version, predicted_anomaly_type;

-- 3. HITL Queue (Tier 2 & Tier 3 operational review backlog)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.hitl_queue` (
  queue_id             STRING    NOT NULL,
  record_id            STRING    NOT NULL,
  assigned_tier        STRING    NOT NULL,
  sla_priority         STRING    NOT NULL,
  enqueued_at          TIMESTAMP NOT NULL,
  sla_due_at           TIMESTAMP NOT NULL,
  confidence_score     FLOAT64   NOT NULL,
  risk_flags_json      JSON,
  original_title       STRING,
  original_artist      STRING,
  suggested_patch_json JSON,
  queue_status         STRING    NOT NULL OPTIONS(description="OPEN | IN_PROGRESS | REVIEWED | ESCALATED")
)
PARTITION BY DATE(enqueued_at)
CLUSTER BY queue_status, sla_priority, assigned_tier;

-- 4. Reviewer Decisions (Human ground-truth feedback & QA audit sample)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.reviewer_decisions` (
  decision_id          STRING    NOT NULL,
  record_id            STRING    NOT NULL,
  reviewer_id          STRING    NOT NULL,
  assigned_tier        STRING    NOT NULL,
  decision             STRING    NOT NULL OPTIONS(description="ACCEPT_PATCH | REJECT_FLAG_CLEAN | ESCALATE_LABEL | OVERRIDE_DEFECT | AUDIT_PASS"),
  reason_code          STRING    NOT NULL,
  review_seconds       INT64     NOT NULL,
  decided_at           TIMESTAMP NOT NULL,
  is_defect_confirmed  BOOL      NOT NULL
)
PARTITION BY DATE(decided_at)
CLUSTER BY assigned_tier, decision, reason_code;

-- 5. Golden Evaluation Set (Frozen stratified benchmark)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.golden_eval_set` (
  record_id             STRING NOT NULL,
  eval_slice            STRING NOT NULL OPTIONS(description="control_clean or defect_<class>"),
  isrc                  STRING,
  track_title           STRING,
  primary_artist        STRING,
  primary_genre         STRING,
  explicit_flag         STRING,
  territory_code        STRING,
  version_tag           STRING,
  expected_anomaly_type STRING NOT NULL,
  expected_is_defective BOOL   NOT NULL,
  expected_tier         STRING NOT NULL,
  label_rationale       STRING,
  dual_labeled          BOOL   NOT NULL
)
CLUSTER BY eval_slice, expected_tier;

-- 6. Evaluation Runs (Versioned regression history)
CREATE TABLE IF NOT EXISTS `driiiportfolio.music_metadata_qa.eval_runs` (
  eval_run_id             STRING    NOT NULL,
  evaluated_at            TIMESTAMP NOT NULL,
  prompt_version          STRING    NOT NULL,
  ruleset_version         STRING    NOT NULL,
  model_id                STRING    NOT NULL,
  golden_sample_size      INT64     NOT NULL,
  precision               FLOAT64   NOT NULL,
  recall                  FLOAT64   NOT NULL,
  f1_score                FLOAT64   NOT NULL,
  false_auto_approve_rate FLOAT64   NOT NULL,
  risk_escalation_recall  FLOAT64   NOT NULL,
  auto_approve_rate       FLOAT64   NOT NULL,
  escalation_rate         FLOAT64   NOT NULL,
  cohens_kappa            FLOAT64   NOT NULL,
  cost_per_1k_audits_usd  FLOAT64   NOT NULL,
  time_reduction_pct      FLOAT64   NOT NULL,
  all_gates_passed        BOOL      NOT NULL
)
PARTITION BY DATE(evaluated_at)
CLUSTER BY prompt_version, model_id;
