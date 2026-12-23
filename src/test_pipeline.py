"""Unit & Integration Test Suite for the Music Metadata QA Pipeline.

Runs with standard library `unittest` (and is also compatible with `pytest`).
Verifies schema integrity, ISO 3901 ISRC regex accuracy, routing threshold
invariants, zero-tolerance risk escalation, and evaluation metric math.
"""

from __future__ import annotations

import csv
import os
import tempfile
import unittest
from collections import Counter

import config
import data_generator
import evaluator
import pipeline


class TestISRCAndRules(unittest.TestCase):
    def test_valid_isrc_regex(self) -> None:
        self.assertTrue(pipeline.is_valid_isrc("USRC17607839"))
        self.assertTrue(pipeline.is_valid_isrc("GBAYE0601498"))
        self.assertTrue(pipeline.is_valid_isrc("MXA012400123"))

    def test_invalid_isrc_regex(self) -> None:
        self.assertFalse(pipeline.is_valid_isrc(""))
        self.assertFalse(pipeline.is_valid_isrc("usrc17607839"))     # lowercase
        self.assertFalse(pipeline.is_valid_isrc("US-RC1-76-07839"))  # hyphens
        self.assertFalse(pipeline.is_valid_isrc("USRC17607"))        # too short
        self.assertFalse(pipeline.is_valid_isrc("12RC17607839"))     # digits in country code

    def test_uncredited_featuring_extraction(self) -> None:
        self.assertEqual(
            pipeline.extract_featuring_from_title("Neon Horizon (feat. Lil Kairo)"),
            "Lil Kairo",
        )
        self.assertEqual(
            pipeline.extract_featuring_from_title("Neon Horizon [ft. Valeria Soto]"),
            "Valeria Soto",
        )
        self.assertIsNone(pipeline.extract_featuring_from_title("Neon Horizon (Radio Edit)"))


class TestRoutingInvariants(unittest.TestCase):
    def test_tier_boundaries(self) -> None:
        self.assertEqual(pipeline.route_record(0.95, [])[0], config.TIER_1_AUTO)
        self.assertEqual(pipeline.route_record(0.90, [])[0], config.TIER_1_AUTO)
        self.assertEqual(pipeline.route_record(0.89, [])[0], config.TIER_2_HITL)
        self.assertEqual(pipeline.route_record(0.55, [])[0], config.TIER_2_HITL)
        self.assertEqual(pipeline.route_record(0.54, [])[0], config.TIER_3_ESCALATE)

    def test_zero_tolerance_risk_override(self) -> None:
        for flag in config.HARD_STOP_RISK_FLAGS:
            tier, priority = pipeline.route_record(0.99, [flag])
            self.assertEqual(tier, config.TIER_3_ESCALATE, f"{flag} must force Tier 3 escalation")
            self.assertEqual(priority, "P1_RISK_OR_PRIORITY")


class TestEndToEndPipeline(unittest.TestCase):
    def test_generate_run_and_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            paths = data_generator.generate_datasets(
                output_dir=tmpdir,
                catalog_size=200,
                golden_size=50,
                seed=123,
            )
            for key in ("raw_catalog", "golden_eval_set", "canonical_reference"):
                self.assertTrue(os.path.exists(paths[key]))

            with open(paths["golden_eval_set"], newline="", encoding="utf-8") as fh:
                golden_rows = list(csv.DictReader(fh))
            self.assertEqual(len(golden_rows), 50)

            summary = pipeline.run_pipeline(data_dir=tmpdir, seed=123)
            self.assertEqual(summary["total_records"], 200)

            report = evaluator.evaluate_predictions(data_dir=tmpdir, seed=123)
            golden_m = report["golden_eval_metrics"]
            self.assertGreaterEqual(golden_m["precision"], 0.80)
            self.assertGreaterEqual(golden_m["recall"], 0.85)
            self.assertEqual(golden_m["risk_escalation_recall"], 1.0)
            self.assertLessEqual(golden_m["false_auto_approve_rate"], 0.05)

    def test_cohens_kappa_math(self) -> None:
        self.assertEqual(evaluator.compute_cohens_kappa([1, 0, 1, 0], [1, 0, 1, 0]), 1.0)
        k = evaluator.compute_cohens_kappa([1, 1, 0, 0, 1, 0], [1, 0, 0, 0, 1, 0])
        self.assertTrue(0.5 < k < 1.0)

    def test_duplicate_isrc_forces_tier_3(self) -> None:
        rec = {
            "isrc": "USRC17607839",
            "track_title": "Test Song",
            "primary_artist": "Elena Gómez",
            "featured_artists": "",
            "primary_genre": "Pop",
            "explicit_flag": "Clean",
            "territory_code": "US",
            "version_tag": "Original",
        }
        rule_res = pipeline.run_deterministic_rules(
            rec,
            isrc_counts=Counter({"USRC17607839": 2}),
            artist_genre_map={"Elena Gómez": "Pop"},
        )
        self.assertIn("DUPLICATE_ISRC_CROSS_ARTIST", rule_res["risk_flags"])


if __name__ == "__main__":
    unittest.main()
