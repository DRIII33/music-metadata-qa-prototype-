-- ============================================================================
-- 03_adhoc_qa_queries.sql
-- Operational QA Drilldowns for Content Operations Leads
-- ============================================================================

-- Q1. Duplicate ISRC Root-Cause Drilldown
SELECT
  r.isrc,
  COUNT(*) AS occurrence_count,
  COUNT(DISTINCT r.primary_artist) AS distinct_artists,
  ARRAY_AGG(r.record_id ORDER BY r.record_id) AS affected_record_ids,
  MIN(r.duration_ms) AS min_duration_ms,
  MAX(r.duration_ms) AS max_duration_ms,
  MAX(r.duration_ms) - MIN(r.duration_ms) AS duration_spread_ms
FROM `driiiportfolio.music_metadata_qa.raw_catalog` r
WHERE r.isrc IS NOT NULL AND r.isrc != ''
GROUP BY r.isrc
HAVING COUNT(*) > 1
ORDER BY duration_spread_ms DESC, occurrence_count DESC;

-- Q2. Reviewer SLA Breach Tracker (Tier 2 & Tier 3)
SELECT
  q.sla_priority,
  q.assigned_tier,
  COUNT(*) AS total_enqueued,
  COUNTIF(d.decided_at <= q.sla_due_at) AS within_sla,
  COUNTIF(d.decided_at > q.sla_due_at)  AS breached_sla,
  ROUND(SAFE_DIVIDE(COUNTIF(d.decided_at <= q.sla_due_at), COUNT(*)) * 100, 1) AS sla_attainment_pct,
  ROUND(AVG(d.review_seconds), 1) AS avg_handle_seconds
FROM `driiiportfolio.music_metadata_qa.hitl_queue` q
LEFT JOIN `driiiportfolio.music_metadata_qa.reviewer_decisions` d
  USING (record_id)
GROUP BY q.sla_priority, q.assigned_tier
ORDER BY q.sla_priority;

-- Q3. Top False-Auto-Approve Offenders (Audit deep-dive)
SELECT
  r.record_id,
  r.label_name,
  r.primary_genre,
  r.gt_anomaly_type,
  r.gt_notes,
  p.confidence_score,
  p.prompt_version,
  p.rationale
FROM `driiiportfolio.music_metadata_qa.agent_predictions` p
JOIN `driiiportfolio.music_metadata_qa.raw_catalog` r
  USING (record_id)
WHERE p.assigned_tier = 'TIER_1_AUTO_APPROVE'
  AND r.gt_is_defective = TRUE
ORDER BY p.confidence_score DESC
LIMIT 25; -- upper display cap (v1.0 full catalog contains 7 false-auto-approves; 2 in golden set)

-- Q4. Weekly Automation-Leverage Trend
SELECT
  DATE_TRUNC(DATE(predicted_at), WEEK) AS week_start,
  COUNT(*) AS tracks_processed,
  ROUND(SAFE_DIVIDE(COUNTIF(assigned_tier = 'TIER_1_AUTO_APPROVE'), COUNT(*)) * 100, 1) AS tier1_auto_pct,
  ROUND(SAFE_DIVIDE(COUNTIF(assigned_tier = 'TIER_2_HITL_REVIEW'), COUNT(*)) * 100, 1)  AS tier2_hitl_pct,
  ROUND(SAFE_DIVIDE(COUNTIF(assigned_tier = 'TIER_3_ESCALATE'), COUNT(*)) * 100, 1)     AS tier3_escalate_pct,
  ROUND(AVG(latency_ms), 1) AS avg_latency_ms
FROM `driiiportfolio.music_metadata_qa.agent_predictions`
GROUP BY week_start
ORDER BY week_start DESC;
