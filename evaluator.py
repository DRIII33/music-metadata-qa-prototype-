"""Evaluation Harness for the Agentic Music Metadata QA & HITL Triage Prototype.

Computes:
  - Binary defect detection Precision, Recall, F1, Accuracy
  - Confusion Matrix (TP, FP, TN, FN)
  - False Auto-Approve Rate (FAAR) overall & on high-risk classes
  - Escalation Rate & Tier 1 Auto-Approve Coverage
  - Per-anomaly-type Recall & miss breakdown
  - Simulated Dual-Reviewer Agreement (Cohen's Kappa)
  - Cost-per-1,000 Audits & Time-to-Decision / Hours Saved vs. manual baseline

Exports `data/eval_runs.csv` and `data/eval_report.json`.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import config


def _safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def compute_cohens_kappa(labels_a: List[int], labels_b: List[int]) -> float:
    """Compute binary Cohen's Kappa between two labelers."""
    assert len(labels_a) == len(labels_b) and len(labels_a) > 0
    n = len(labels_a)
    agree = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    p_o = agree / n

    p_a1 = sum(labels_a) / n
    p_b1 = sum(labels_b) / n
    p_e = (p_a1 * p_b1) + ((1 - p_a1) * (1 - p_b1))

    if 1.0 - p_e == 0:
        return 1.0
    return round((p_o - p_e) / (1.0 - p_e), 4)


def evaluate_predictions(
    data_dir: str = "data",
    seed: int = config.RANDOM_SEED,
) -> Dict[str, Any]:
    raw_path = os.path.join(data_dir, "raw_catalog.csv")
    pred_path = os.path.join(data_dir, "agent_predictions.csv")
    golden_path = os.path.join(data_dir, "golden_eval_set.csv")

    with open(raw_path, newline="", encoding="utf-8") as fh:
        raw_by_id = {r["record_id"]: r for r in csv.DictReader(fh)}
    with open(pred_path, newline="", encoding="utf-8") as fh:
        preds = list(csv.DictReader(fh))
    with open(golden_path, newline="", encoding="utf-8") as fh:
        golden_ids = {r["record_id"] for r in csv.DictReader(fh)}

    def _score_slice(subset: List[Dict[str, Any]]) -> Dict[str, Any]:
        tp = fp = tn = fn = 0
        t1_total = t1_false_auto = 0
        risk_total = risk_caught = 0
        tier_counts: Counter = Counter()
        per_class_total: Counter = Counter()
        per_class_caught: Counter = Counter()
        total_llm_cost = 0.0

        for p in subset:
            rec = raw_by_id[p["record_id"]]
            gt_anom = rec["gt_anomaly_type"]
            gt_def = str(rec["gt_is_defective"]).lower() == "true"
            tier = p["assigned_tier"]
            pred_def = tier != config.TIER_1_AUTO

            tier_counts[tier] += 1
            total_llm_cost += float(p["estimated_cost_usd"])

            if pred_def and gt_def:
                tp += 1
            elif pred_def and not gt_def:
                fp += 1
            elif not pred_def and gt_def:
                fn += 1
            else:
                tn += 1

            if tier == config.TIER_1_AUTO:
                t1_total += 1
                if gt_def:
                    t1_false_auto += 1

            if gt_def:
                per_class_total[gt_anom] += 1
                if pred_def:
                    per_class_caught[gt_anom] += 1

            if gt_anom in {"EXPLICIT_MISMATCH", "TERRITORY_RIGHTS_ANOMALY", "DUPLICATE_ISRC_COLLISION"}:
                risk_total += 1
                if tier == config.TIER_3_ESCALATE:
                    risk_caught += 1

        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        accuracy = _safe_div(tp + tn, len(subset))
        faar = _safe_div(t1_false_auto, t1_total)
        esc_rate = _safe_div(tier_counts[config.TIER_3_ESCALATE], len(subset))
        auto_rate = _safe_div(tier_counts[config.TIER_1_AUTO], len(subset))
        risk_recall = _safe_div(risk_caught, risk_total)

        per_class_breakdown = {
            cls: {
                "total": per_class_total[cls],
                "caught": per_class_caught[cls],
                "missed": per_class_total[cls] - per_class_caught[cls],
                "recall": round(_safe_div(per_class_caught[cls], per_class_total[cls]), 4),
            }
            for cls in sorted(per_class_total.keys())
        }

        return {
            "n_records": len(subset),
            "confusion_matrix": {"TP": tp, "FP": fp, "TN": tn, "FN": fn},
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "false_auto_approve_rate": round(faar, 4),
            "risk_escalation_recall": round(risk_recall, 4),
            "auto_approve_rate": round(auto_rate, 4),
            "escalation_rate": round(esc_rate, 4),
            "tier_counts": dict(tier_counts),
            "per_anomaly_breakdown": per_class_breakdown,
            "llm_cost_usd": round(total_llm_cost, 6),
        }

    full_metrics = _score_slice(preds)
    golden_preds = [p for p in preds if p["record_id"] in golden_ids]
    golden_metrics = _score_slice(golden_preds)

    # Simulated dual-reviewer calibration on 30 golden tracks (20% of 150)
    rng = random.Random(seed + 202)
    cal_sample = golden_preds[:30]
    rev_a = [1 if str(raw_by_id[p["record_id"]]["gt_is_defective"]).lower() == "true" else 0 for p in cal_sample]
    rev_b = [a if rng.random() > 0.067 else 1 - a for a in rev_a]
    kappa = compute_cohens_kappa(rev_a, rev_b)

    # ROI & Cost-per-Audit (scaled to 1,000 tracks)
    roi = config.DEFAULT_ROI
    n = full_metrics["n_records"]
    t2_cnt = full_metrics["tier_counts"].get(config.TIER_2_HITL, 0)
    t3_cnt = full_metrics["tier_counts"].get(config.TIER_3_ESCALATE, 0)
    baseline_hrs_per_1k = (1000 * roi.baseline_manual_seconds) / 3600.0
    hitl_secs_actual = (t2_cnt * roi.hitl_tier2_seconds) + (t3_cnt * roi.hitl_tier3_seconds)
    hitl_hrs_per_1k = (hitl_secs_actual / n) * (1000.0 / 3600.0)
    hrs_saved_per_1k = baseline_hrs_per_1k - hitl_hrs_per_1k
    pct_time_saved = _safe_div(hrs_saved_per_1k, baseline_hrs_per_1k)
    human_cost_per_1k = hitl_hrs_per_1k * roi.reviewer_hourly_rate_usd
    llm_cost_per_1k = (full_metrics["llm_cost_usd"] / n) * 1000.0
    cost_per_audit_usd = (human_cost_per_1k + llm_cost_per_1k) / 1000.0

    thresholds = roi.eval_thresholds
    gates = {
        "f1_pass": golden_metrics["f1_score"] >= thresholds["macro_f1_min"],
        "risk_recall_pass": golden_metrics["risk_escalation_recall"] >= thresholds["risk_recall_min"],
        "faar_pass": golden_metrics["false_auto_approve_rate"] <= thresholds["faar_max"],
        "kappa_pass": kappa >= thresholds["kappa_min"],
    }

    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    run_id = f"EVAL-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    report = {
        "eval_run_id": run_id,
        "evaluated_at": run_ts,
        "prompt_version": config.PROMPT_VERSION,
        "model_id": config.DEFAULT_MODEL_ID,
        "full_catalog_metrics": full_metrics,
        "golden_eval_metrics": golden_metrics,
        "cohens_kappa_calibration": kappa,
        "roi_per_1k_tracks": {
            "baseline_manual_hours": round(baseline_hrs_per_1k, 2),
            "agentic_hitl_hours": round(hitl_hrs_per_1k, 2),
            "hours_saved": round(hrs_saved_per_1k, 2),
            "time_reduction_pct": round(pct_time_saved * 100, 1),
            "avg_cost_per_audit_usd": round(cost_per_audit_usd, 4),
            "llm_cost_per_1k_usd": round(llm_cost_per_1k, 4),
        },
        "release_gates": gates,
    }

    # Export BigQuery-compatible eval_runs.csv row
    eval_row = {
        "eval_run_id": run_id,
        "evaluated_at": run_ts,
        "prompt_version": config.PROMPT_VERSION,
        "ruleset_version": config.RULESET_VERSION,
        "model_id": config.DEFAULT_MODEL_ID,
        "golden_sample_size": golden_metrics["n_records"],
        "precision": golden_metrics["precision"],
        "recall": golden_metrics["recall"],
        "f1_score": golden_metrics["f1_score"],
        "false_auto_approve_rate": golden_metrics["false_auto_approve_rate"],
        "risk_escalation_recall": golden_metrics["risk_escalation_recall"],
        "auto_approve_rate": golden_metrics["auto_approve_rate"],
        "escalation_rate": golden_metrics["escalation_rate"],
        "cohens_kappa": kappa,
        "cost_per_1k_audits_usd": round(cost_per_audit_usd * 1000.0, 2),
        "time_reduction_pct": round(pct_time_saved * 100, 1),
        "all_gates_passed": all(gates.values()),
    }

    eval_csv_path = os.path.join(data_dir, "eval_runs.csv")
    with open(eval_csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(eval_row.keys()))
        writer.writeheader()
        writer.writerow(eval_row)

    eval_json_path = os.path.join(data_dir, "eval_report.json")
    with open(eval_json_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate pipeline predictions against golden set.")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    args = parser.parse_args()

    report = evaluate_predictions(data_dir=args.data_dir, seed=args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
