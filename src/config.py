"""Configuration for the Agentic Music Metadata QA & HITL Triage Prototype.

Centralizes routing thresholds, BigQuery dataset/table identifiers, controlled
metadata taxonomies, anomaly-injection weights, and ROI planning assumptions.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple


# ---------------------------------------------------------------------------
# Routing & Risk Policy Thresholds
# ---------------------------------------------------------------------------
AUTO_APPROVE_THRESHOLD: float = 0.90   # Tier 1: Auto-Approve (>= 0.90, zero risk flags)
HITL_MIN_THRESHOLD: float = 0.55       # Tier 2: HITL Review (0.55 - 0.89)
# Anything < 0.55 OR carrying any hard-stop risk flag routes to Tier 3 Escalate.

TIER_1_AUTO: str = "TIER_1_AUTO_APPROVE"
TIER_2_HITL: str = "TIER_2_HITL_REVIEW"
TIER_3_ESCALATE: str = "TIER_3_ESCALATE"

# Risk flags that ALWAYS force Tier 3 escalation regardless of confidence score
HARD_STOP_RISK_FLAGS: Set[str] = {
    "EXPLICIT_MISMATCH",
    "TERRITORY_RIGHTS_CONFLICT",
    "DUPLICATE_ISRC_CROSS_ARTIST",
    "INVALID_TERRITORY_CODE",
    "MISSING_RIGHTS_TERRITORY",
    "SPAM_OR_POLICY_SIGNAL",
}

# ---------------------------------------------------------------------------
# Prompt, Model & Pipeline Versioning
# ---------------------------------------------------------------------------
PROMPT_VERSION: str = "triage_v1.0"
RULESET_VERSION: str = "rules_v1.0"
DEFAULT_MODEL_ID: str = os.getenv("QA_MODEL_ID", "local-calibrated-fallback-v1")
LLM_PROVIDER: str = os.getenv("QA_LLM_PROVIDER", "mock")  # "mock" | "gemini" | "openai"

# ---------------------------------------------------------------------------
# BigQuery Dataset & Table Identifiers
# ---------------------------------------------------------------------------
GCP_PROJECT_ID: str = os.getenv("GCP_PROJECT_ID", "driiiportfolio")
BQ_DATASET: str = os.getenv("BQ_DATASET", "music_metadata_qa")

BQ_TABLES: Dict[str, str] = {
    "raw_catalog": f"{GCP_PROJECT_ID}.{BQ_DATASET}.raw_catalog",
    "agent_predictions": f"{GCP_PROJECT_ID}.{BQ_DATASET}.agent_predictions",
    "hitl_queue": f"{GCP_PROJECT_ID}.{BQ_DATASET}.hitl_queue",
    "reviewer_decisions": f"{GCP_PROJECT_ID}.{BQ_DATASET}.reviewer_decisions",
    "golden_eval_set": f"{GCP_PROJECT_ID}.{BQ_DATASET}.golden_eval_set",
    "eval_runs": f"{GCP_PROJECT_ID}.{BQ_DATASET}.eval_runs",
}

# ---------------------------------------------------------------------------
# Controlled DDEX-Inspired Taxonomies
# ---------------------------------------------------------------------------
CONTROLLED_GENRES: List[str] = [
    "Pop",
    "Hip-Hop/Rap",
    "R&B/Soul",
    "Rock",
    "Alternative",
    "Electronic",
    "Jazz",
    "Classical",
    "Latin",
    "Country",
    "Ambient",
    "Folk",
    "Metal",
    "Reggae",
    "Soundtrack",
]

VALID_TERRITORY_CODES: Set[str] = {
    "US", "CA", "GB", "DE", "FR", "JP", "AU", "BR", "MX", "ES",
    "IT", "NL", "SE", "NO", "KR", "IN", "WW",
}

VALID_VERSION_TAGS: Set[str] = {
    "Original",
    "Radio Edit",
    "Remaster",
    "Live",
    "Acoustic",
    "Instrumental",
    "Extended Mix",
    "Clean Edit",
    "Explicit Version",
    "Demo",
}

EXPLICIT_TITLE_MARKERS: Tuple[str, ...] = (
    "explicit",
    "uncensored",
    "dirty",
    "nsfw",
    "parental advisory",
)

CLEAN_TITLE_MARKERS: Tuple[str, ...] = (
    "radio edit",
    "clean",
    "edited",
    "censored",
)

FEATURING_PATTERNS: Tuple[str, ...] = (
    r"\(\s*(?:feat\.?|ft\.?|featuring|with)\s+([^)]+)\)",
    r"\[\s*(?:feat\.?|ft\.?|featuring|with)\s+([^\]]+)\]",
    r"\s+(?:feat\.?|ft\.?|featuring)\s+([^-(]+)$",
)

# ISO 3901 ISRC: 2-letter country + 3-char registrant + 2-digit year + 5-digit designation
ISRC_REGEX: str = r"^[A-Z]{2}[A-Z0-9]{3}\d{2}\d{5}$"

# ---------------------------------------------------------------------------
# Dataset Generation & Anomaly Injection Weights
# ---------------------------------------------------------------------------
RANDOM_SEED: int = 42
CATALOG_SIZE: int = 1000
GOLDEN_EVAL_SIZE: int = 150
CLEAN_RATIO: float = 0.56  # ~56% clean records, ~44% containing injected defects

ANOMALY_WEIGHTS: Dict[str, float] = {
    "ISRC_MALFORMED": 0.14,
    "ISRC_MISSING": 0.10,
    "DUPLICATE_ISRC_COLLISION": 0.12,
    "SWAPPED_ARTIST_TITLE": 0.12,
    "UNCREDITED_FEATURING": 0.15,
    "CASING_DIACRITIC_DRIFT": 0.13,
    "GENRE_DRIFT": 0.09,
    "EXPLICIT_MISMATCH": 0.07,
    "REMASTER_VERSION_COLLISION": 0.04,
    "TERRITORY_RIGHTS_ANOMALY": 0.04,
}

# SLA Targets (business hours)
SLA_HOURS: Dict[str, int] = {
    "P1_RISK_OR_PRIORITY": 4,
    "P2_STANDARD_HITL": 24,
    "P3_EDITORIAL_DISPUTE": 48,
}

# ---------------------------------------------------------------------------
# ROI & Cost Planning Assumptions (Modeled Defaults)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ROIAssumptions:
    baseline_manual_seconds: float = 180.0
    hitl_tier2_seconds: float = 75.0
    hitl_tier3_seconds: float = 210.0
    reviewer_hourly_rate_usd: float = 42.0
    llm_cost_per_1k_calls_usd: float = 0.45
    defect_escape_remediation_usd: float = 65.0
    monthly_catalog_volume: int = 100_000
    eval_thresholds: Dict[str, float] = field(
        default_factory=lambda: {
            "macro_f1_min": 0.85,
            "risk_recall_min": 0.95,
            "faar_max": 0.02,
            "kappa_min": 0.80,
        }
    )


DEFAULT_ROI = ROIAssumptions()
