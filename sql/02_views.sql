-- ============================================================================
-- 02_views.sql
-- Production Analytics Views for Looker Studio & Operational Monitoring
-- ============================================================================

-- 1. HITL Priority Queue (Active backlog sorted by SLA urgency)
CREATE OR REPLACE VIEW `driiiportfolio.music_metadata_qa.vw_hitl_priority_queue` AS
SELECT
  q.queue_id,
  q.record_id,
  q.assigned_tier,
  q.sla_priority,
  q.queue_status,
  q.enqueued_at,
  q.sla_due_at,
  TIMESTAMP_DIFF(q.sla_due_at, CURRENT_TIMESTAMP(), MINUTE) AS minutes_until_sla_breach,
  q.confidence_score,
  q.original_artist,
  q.original_title,
  r.primary_genre,
  r.label_name,
  r.territory_code,
  q.risk_flags_json,
  q.suggested_patch_json
FROM `driiiportfolio.music_metadata_qa.hitl_queue` q
JOIN `driiiportfolio.music_metadata_qa.raw_catalog` r
  USING (record_id)
WHERE q.queue_status IN ('OPEN', 'IN_PROGRESS', 'REVIEWED')
ORDER BY
  CASE q.sla_priority
    WHEN 'P1_RISK_OR_PRIORITY' THEN 1
    WHEN 'P2_STANDARD_HITL' THEN 2
    ELSE 3
  END,
  q.sla_due_at ASC;

-- 2. Eval Scoreboard (Latest & historical golden-set performance gates)
CREATE OR REPLACE VIEW `driiiportfolio.music_metadata_qa.vw_eval_scoreboard` AS
SELECT
  eval_run_id,
  evaluated_at,
  prompt_version,
  ruleset_version,
  model_id,
  golden_sample_size,
  ROUND(precision * 100, 1)               AS precision_pct,
  ROUND(recall * 100, 1)                  AS recall_pct,
  ROUND(f1_score * 100, 1)                AS f1_pct,
  ROUND(false_auto_approve_rate * 100, 2) AS faar_pct,
  ROUND(risk_escalation_recall * 100, 1)  AS risk_recall_pct,
  ROUND(auto_approve_rate * 100, 1)       AS auto_approve_pct,
  ROUND(escalation_rate * 100, 1)         AS escalation_pct,
  cohens_kappa,
  cost_per_1k_audits_usd,
  time_reduction_pct,
  all_gates_passed,
  CASE
    WHEN false_auto_approve_rate > 0.03 THEN 'KILL_SWITCH_REVIEW'
    WHEN all_gates_passed THEN 'PROMOTE_ELIGIBLE'
    ELSE 'HOLD_CALIBRATE'
  END AS release_status
FROM `driiiportfolio.music_metadata_qa.eval_runs`
ORDER BY evaluated_at DESC;

-- 3. Anomaly Error Breakdown (Per defect class recall & miss rate)
CREATE OR REPLACE VIEW `driiiportfolio.music_metadata_qa.vw_anomaly_error_breakdown` AS
WITH joined AS (
  SELECT
    r.gt_anomaly_type,
    r.gt_is_defective,
    p.assigned_tier,
    p.confidence_score,
    (p.assigned_tier != 'TIER_1_AUTO_APPROVE') AS pred_defective
  FROM `driiiportfolio.music_metadata_qa.raw_catalog` r
  JOIN `driiiportfolio.music_metadata_qa.agent_predictions` p
    USING (record_id)
)
SELECT
  gt_anomaly_type,
  COUNT(*) AS total_tracks,
  COUNTIF(pred_defective AND gt_is_defective) AS caught_count,
  COUNTIF(NOT pred_defective AND gt_is_defective) AS missed_false_auto_count,
  COUNTIF(pred_defective AND NOT gt_is_defective) AS false_positive_count,
  ROUND(SAFE_DIVIDE(COUNTIF(pred_defective AND gt_is_defective), NULLIF(COUNTIF(gt_is_defective), 0)) * 100, 2) AS recall_pct,
  ROUND(AVG(confidence_score), 3) AS avg_confidence
FROM joined
GROUP BY gt_anomaly_type
ORDER BY missed_false_auto_count DESC, total_tracks DESC;

-- 4. ROI & Impact Summary (Automation leverage per batch)
CREATE OR REPLACE VIEW `driiiportfolio.music_metadata_qa.vw_roi_impact_summary` AS
WITH tier_rollup AS (
  SELECT
    batch_id,
    COUNT(*) AS total_tracks,
    COUNTIF(assigned_tier = 'TIER_1_AUTO_APPROVE') AS tier1_count,
    COUNTIF(assigned_tier = 'TIER_2_HITL_REVIEW')  AS tier2_count,
    COUNTIF(assigned_tier = 'TIER_3_ESCALATE')     AS tier3_count,
    SUM(estimated_cost_usd) AS total_llm_cost_usd
  FROM `driiiportfolio.music_metadata_qa.agent_predictions`
  GROUP BY batch_id
)
SELECT
  batch_id,
  total_tracks,
  tier1_count,
  tier2_count,
  tier3_count,
  ROUND(SAFE_DIVIDE(tier1_count, total_tracks) * 100, 1) AS auto_approve_pct,
  ROUND((total_tracks * 180.0) / 3600.0, 2) AS baseline_manual_hours,
  ROUND((tier2_count * 75.0 + tier3_count * 210.0) / 3600.0, 2) AS agentic_hitl_hours,
  ROUND(((total_tracks * 180.0) - (tier2_count * 75.0 + tier3_count * 210.0)) / 3600.0, 2) AS hours_saved,
  ROUND(SAFE_DIVIDE((total_tracks * 180.0) - (tier2_count * 75.0 + tier3_count * 210.0), total_tracks * 180.0) * 100, 1) AS time_reduction_pct,
  ROUND(total_llm_cost_usd, 4) AS total_llm_cost_usd
FROM tier_rollup;

-- 5. Model Drift Monitor (Override rate & confidence shift by genre/week)
CREATE OR REPLACE VIEW `driiiportfolio.music_metadata_qa.vw_model_drift_monitor` AS
SELECT
  DATE_TRUNC(DATE(p.predicted_at), WEEK) AS eval_week,
  p.prompt_version,
  r.primary_genre,
  COUNT(*) AS total_reviewed,
  ROUND(AVG(p.confidence_score), 3) AS avg_confidence,
  ROUND(SAFE_DIVIDE(COUNTIF(d.decision IN ('REJECT_FLAG_CLEAN', 'OVERRIDE_DEFECT')), COUNT(*)) * 100, 2) AS override_rate_pct,
  ROUND(AVG(d.review_seconds), 1) AS avg_review_seconds
FROM `driiiportfolio.music_metadata_qa.agent_predictions` p
JOIN `driiiportfolio.music_metadata_qa.raw_catalog` r
  USING (record_id)
JOIN `driiiportfolio.music_metadata_qa.reviewer_decisions` d
  USING (record_id)
GROUP BY eval_week, p.prompt_version, r.primary_genre
HAVING COUNT(*) >= 5
ORDER BY eval_week DESC, override_rate_pct DESC;
