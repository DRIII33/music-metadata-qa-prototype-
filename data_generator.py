"""Hybrid / Seeded DDEX-Inspired Music Metadata Generator.

Produces:
  1. `data/raw_catalog.csv` — 1,000 realistic DDEX-style tracks with controlled
     injected anomalies spanning 10 defect classes.
  2. `data/golden_eval_set.csv` — Stratified 150-track benchmark subset with
     ground-truth anomaly labels and expected routing tiers.
  3. `data/canonical_reference.csv` — Clean reference catalog used for candidate
     matching inside the triage pipeline.

Designed to run standalone with zero network dependencies (deterministic seed),
while accepting optional public CSV seeds (e.g., MusicBrainz / FMA metadata).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import config


# ---------------------------------------------------------------------------
# Realistic Seed Pools (public/synthetic, no proprietary platform data)
# ---------------------------------------------------------------------------
ARTISTS: List[Tuple[str, str]] = [
    ("Elena Gómez", "Pop"),
    ("Marcus Vance", "Hip-Hop/Rap"),
    ("Sora Takahashi", "Electronic"),
    ("Lukas Lindqvist", "Alternative"),
    ("Amara Okafor", "R&B/Soul"),
    ("Camille Laurent", "Pop"),
    ("Devon Brooks", "Hip-Hop/Rap"),
    ("Nadia Haddad", "Electronic"),
    ("Tomás Herrera", "Latin"),
    ("Hana Kim", "Pop"),
    ("Caleb Mercer", "Country"),
    ("Freya Holm", "Ambient"),
    ("Ramiro Cruz", "Latin"),
    ("Tessa Sterling", "Rock"),
    ("Kenji Sato", "Jazz"),
    ("Mina Al-Mansoor", "R&B/Soul"),
    ("Jules Moreau", "Alternative"),
    ("Clara Voss", "Classical"),
    ("Owen Gallagher", "Folk"),
    ("Zara Patel", "Electronic"),
    ("Dante Morales", "Reggae"),
    ("Ingrid Solberg", "Metal"),
    ("Rafael Silva", "Latin"),
    ("Maya Lin", "Soundtrack"),
]

FEATURED_POOL: List[str] = [
    "Lil Kairo", "Sora Takahashi", "Amara Okafor", "Milo Hayes",
    "Valeria Soto", "Kobe Reed", "Chloé Martin", "Niko Petrov",
]

TITLE_PREFIXES: List[str] = [
    "Midnight", "Electric", "Velvet", "Golden", "Neon", "Quiet", "Broken",
    "Solar", "Echoes of", "Chasing", "Paper", "Glass", "Silver", "Distant",
    "Northern", "Summer", "Afterglow", "Fading", "Wild", "Gravity",
]

TITLE_NOUNS: List[str] = [
    "Horizon", "Signals", "Rain", "Harbor", "Boulevard", "Dreams", "Heartbeat",
    "Static", "Orbits", "Memories", "Shadows", "Tides", "Skyline", "Mirrors",
    "Lanterns", "Highway", "Silhouettes", "Echo", "Coastline", "Stars",
]

LABELS: List[str] = [
    "Northstar Recordings", "Solstice Music Group", "Harborline Records",
    "Pacific Echo Label", "Meridian Audio", "Cedar Street Sounds",
    "Velvet Groove Collective", "Summit Indie Distro",
]

HALLUCINATED_GENRES: List[str] = [
    "Post-Cyberpunk Lo-Fi Trap", "Neo-Ambient Chillwave Fusion",
    "Experimental Synth-Folk-Core", "Hyper-Pop Baroque",
]


def _make_isrc(rng: random.Random, country: str, registrant: str, year: int, seq: int) -> str:
    """Format a valid ISO 3901 12-character ISRC."""
    return f"{country.upper()}{registrant.upper()}{year % 100:02d}{seq:05d}"


def _make_upc(rng: random.Random) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(12))


def _expected_tier_for_anomaly(anomaly_type: str) -> str:
    if anomaly_type == "CLEAN":
        return config.TIER_1_AUTO
    if anomaly_type in {
        "EXPLICIT_MISMATCH",
        "TERRITORY_RIGHTS_ANOMALY",
        "DUPLICATE_ISRC_COLLISION",
    }:
        return config.TIER_3_ESCALATE
    return config.TIER_2_HITL


def _build_clean_record(
    idx: int,
    rng: random.Random,
    base_time: datetime,
    batch_id: str,
) -> Dict[str, Any]:
    artist, genre = rng.choice(ARTISTS)
    prefix = rng.choice(TITLE_PREFIXES)
    noun = rng.choice(TITLE_NOUNS)
    title = f"{prefix} {noun}"
    version_tag = rng.choices(
        ["Original", "Radio Edit", "Remaster", "Live", "Acoustic", "Instrumental"],
        weights=[0.55, 0.12, 0.12, 0.07, 0.07, 0.07],
        k=1,
    )[0]
    if version_tag != "Original":
        title_display = f"{title} ({version_tag})"
    else:
        title_display = title

    featured = ""
    if rng.random() < 0.22:
        feat_pick = rng.choice([f for f in FEATURED_POOL if f != artist])
        featured = feat_pick

    country = rng.choice(["US", "GB", "CA", "DE", "JP", "MX", "FR", "SE"])
    registrant = "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=3))
    year = rng.randint(2018, 2026)
    isrc = _make_isrc(rng, country, registrant, year, 10000 + idx)

    release_date = (base_time - timedelta(days=rng.randint(1, 1800))).strftime("%Y-%m-%d")
    duration_ms = rng.randint(135_000, 320_000)
    explicit_flag = "Explicit" if (genre == "Hip-Hop/Rap" and rng.random() < 0.45) else "Clean"
    territory = rng.choices(["WW", "US", "CA", "GB", "DE", "JP", "MX"], weights=[0.50, 0.20, 0.08, 0.07, 0.05, 0.05, 0.05])[0]
    label = rng.choice(LABELS)

    return {
        "batch_id": batch_id,
        "record_id": f"TRK-{idx:05d}",
        "ingested_at": (base_time + timedelta(minutes=idx % 120)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_type": "public_seeded",
        "isrc": isrc,
        "upc_ean": _make_upc(rng),
        "track_title": title_display,
        "primary_artist": artist,
        "featured_artists": featured,
        "album_title": f"{prefix} Sessions",
        "release_date": release_date,
        "duration_ms": duration_ms,
        "primary_genre": genre,
        "explicit_flag": explicit_flag,
        "territory_code": territory,
        "label_name": label,
        "version_tag": version_tag,
        # Ground-truth audit columns (excluded from agent inference inputs)
        "gt_anomaly_type": "CLEAN",
        "gt_is_defective": False,
        "gt_expected_tier": config.TIER_1_AUTO,
        "gt_notes": "Clean DDEX-compliant baseline record",
    }


def _inject_anomaly(
    rec: Dict[str, Any],
    anomaly_type: str,
    rng: random.Random,
    prior_clean_pool: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Mutate a clean record in-place with a single tracked defect class."""
    r = dict(rec)
    r["gt_anomaly_type"] = anomaly_type
    r["gt_is_defective"] = True
    r["gt_expected_tier"] = _expected_tier_for_anomaly(anomaly_type)

    if anomaly_type == "ISRC_MALFORMED":
        mode = rng.choice(["lowercase", "short", "bad_chars", "hyphenated"])
        if mode == "lowercase":
            r["isrc"] = r["isrc"].lower()
        elif mode == "short":
            r["isrc"] = r["isrc"][:9]
        elif mode == "bad_chars":
            r["isrc"] = r["isrc"][:5] + "X9$" + r["isrc"][8:]
        else:
            r["isrc"] = f"{r['isrc'][:2]}-{r['isrc'][2:5]}-{r['isrc'][5:7]}-{r['isrc'][7:]}"
        r["gt_notes"] = f"Malformed ISRC format ({mode})"

    elif anomaly_type == "ISRC_MISSING":
        r["isrc"] = ""
        r["gt_notes"] = "Missing required ISRC identifier"

    elif anomaly_type == "DUPLICATE_ISRC_COLLISION" and prior_clean_pool:
        donor = rng.choice(prior_clean_pool)
        r["isrc"] = donor["isrc"]
        r["duration_ms"] = int(donor["duration_ms"]) + rng.choice([-42000, 38000, 55000])
        r["gt_notes"] = f"Duplicate ISRC colliding with {donor['record_id']} ({donor['primary_artist']})"

    elif anomaly_type == "SWAPPED_ARTIST_TITLE":
        r["primary_artist"], r["track_title"] = r["track_title"], r["primary_artist"]
        r["gt_notes"] = "Primary artist and track title fields swapped"

    elif anomaly_type == "UNCREDITED_FEATURING":
        feat_pick = rng.choice([f for f in FEATURED_POOL if f != r["primary_artist"]])
        marker = rng.choice(["feat.", "ft.", "featuring"])
        r["track_title"] = f"{r['track_title']} ({marker} {feat_pick})"
        r["featured_artists"] = ""
        r["gt_notes"] = f"Featuring artist '{feat_pick}' embedded in title instead of structured field"

    elif anomaly_type == "CASING_DIACRITIC_DRIFT":
        if rng.random() < 0.5:
            r["track_title"] = r["track_title"].upper() + "  "
            r["gt_notes"] = "ALL-CAPS title and trailing whitespace"
        else:
            replacements = [("ó", "o"), ("é", "e"), ("á", "a"), ("í", "i"), ("ñ", "n")]
            orig = r["primary_artist"]
            mut = orig
            for a, b in replacements:
                mut = mut.replace(a, b)
            if mut == orig:
                mut = orig.lower()
            r["primary_artist"] = mut
            r["gt_notes"] = "Stripped diacritic or non-canonical artist casing"

    elif anomaly_type == "GENRE_DRIFT":
        if rng.random() < 0.6:
            other_genres = [g for g in config.CONTROLLED_GENRES if g != r["primary_genre"]]
            r["primary_genre"] = rng.choice(other_genres)
            r["gt_notes"] = "Genre mismatch inconsistent with artist baseline"
        else:
            r["primary_genre"] = rng.choice(HALLUCINATED_GENRES)
            r["gt_notes"] = "Non-taxonomy hallucinated genre value"

    elif anomaly_type == "EXPLICIT_MISMATCH":
        if r["explicit_flag"] == "Explicit":
            r["explicit_flag"] = "Clean"
            r["track_title"] = f"{r['track_title']} (Explicit)"
            r["gt_notes"] = "Track marked Clean while title indicates Explicit content"
        else:
            r["explicit_flag"] = "Clean"
            r["track_title"] = f"{r['track_title']} [Uncensored]"
            r["gt_notes"] = "Uncensored marker conflicts with Clean flag"

    elif anomaly_type == "REMASTER_VERSION_COLLISION":
        r["track_title"] = f"{r['track_title'].split(' (')[0]} (2024 Remaster)"
        r["version_tag"] = "Radio Edit"
        r["gt_notes"] = "Title version suffix conflicts with structured version_tag"

    elif anomaly_type == "TERRITORY_RIGHTS_ANOMALY":
        if rng.random() < 0.5:
            r["territory_code"] = ""
            r["gt_notes"] = "Missing required rights territory code"
        else:
            r["territory_code"] = rng.choice(["XX", "ZZ", "USA", "EUR"])
            r["gt_notes"] = f"Invalid ISO-3166 territory code: {r['territory_code']}"

    else:
        # Fallback if prior_clean_pool was empty
        r["gt_anomaly_type"] = "ISRC_MISSING"
        r["isrc"] = ""
        r["gt_expected_tier"] = config.TIER_2_HITL
        r["gt_notes"] = "Missing required ISRC identifier"

    return r


def _load_optional_public_seed(seed_csv: Optional[str]) -> List[Dict[str, str]]:
    if not seed_csv or not os.path.exists(seed_csv):
        return []
    rows: List[Dict[str, str]] = []
    with open(seed_csv, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append(row)
    return rows


def generate_datasets(
    output_dir: str = "data",
    catalog_size: int = config.CATALOG_SIZE,
    golden_size: int = config.GOLDEN_EVAL_SIZE,
    seed: int = config.RANDOM_SEED,
    public_seed_csv: Optional[str] = None,
) -> Dict[str, str]:
    """Generate raw_catalog.csv, golden_eval_set.csv, and canonical_reference.csv."""
    os.makedirs(output_dir, exist_ok=True)
    rng = random.Random(seed)
    base_time = datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc)
    batch_id = f"BATCH-{base_time.strftime('%Y%m%d')}-001"

    public_rows = _load_optional_public_seed(public_seed_csv)
    anomaly_types = list(config.ANOMALY_WEIGHTS.keys())
    anomaly_probs = list(config.ANOMALY_WEIGHTS.values())

    catalog: List[Dict[str, Any]] = []
    canonical_ref: List[Dict[str, Any]] = []
    clean_pool: List[Dict[str, Any]] = []

    for idx in range(1, catalog_size + 1):
        rec = _build_clean_record(idx, rng, base_time, batch_id)
        if public_rows:
            src = public_rows[(idx - 1) % len(public_rows)]
            if src.get("track_title"):
                rec["track_title"] = src["track_title"].strip()
            if src.get("primary_artist"):
                rec["primary_artist"] = src["primary_artist"].strip()
            if src.get("isrc"):
                rec["isrc"] = src["isrc"].strip().upper()
            rec["source_type"] = "public_hybrid_seed"

        canonical_ref.append(
            {
                "record_id": rec["record_id"],
                "isrc": rec["isrc"],
                "track_title": rec["track_title"],
                "primary_artist": rec["primary_artist"],
                "featured_artists": rec["featured_artists"],
                "primary_genre": rec["primary_genre"],
                "explicit_flag": rec["explicit_flag"],
                "version_tag": rec["version_tag"],
                "duration_ms": rec["duration_ms"],
            }
        )

        if rng.random() < config.CLEAN_RATIO:
            catalog.append(rec)
            clean_pool.append(rec)
        else:
            defect = rng.choices(anomaly_types, weights=anomaly_probs, k=1)[0]
            mutated = _inject_anomaly(rec, defect, rng, clean_pool)
            catalog.append(mutated)

    # Build stratified golden_eval_set (~50% clean, ~50% balanced across defect classes)
    clean_records = [r for r in catalog if r["gt_anomaly_type"] == "CLEAN"]
    by_defect: Dict[str, List[Dict[str, Any]]] = {}
    for r in catalog:
        if r["gt_anomaly_type"] != "CLEAN":
            by_defect.setdefault(r["gt_anomaly_type"], []).append(r)

    target_clean = golden_size // 2
    golden_rows: List[Dict[str, Any]] = []
    chosen_ids = set()

    rng.shuffle(clean_records)
    for r in clean_records[:target_clean]:
        golden_rows.append(_to_golden_row(r, "control_clean"))
        chosen_ids.add(r["record_id"])

    remaining = golden_size - len(golden_rows)
    per_class = max(1, remaining // max(1, len(by_defect)))
    for defect_name in sorted(by_defect.keys()):
        bucket = by_defect[defect_name]
        rng.shuffle(bucket)
        for r in bucket[:per_class]:
            if r["record_id"] not in chosen_ids and len(golden_rows) < golden_size:
                golden_rows.append(_to_golden_row(r, f"defect_{defect_name.lower()}"))
                chosen_ids.add(r["record_id"])

    # Fill any remainder from remaining defective records
    if len(golden_rows) < golden_size:
        leftovers = [r for r in catalog if r["gt_anomaly_type"] != "CLEAN" and r["record_id"] not in chosen_ids]
        rng.shuffle(leftovers)
        for r in leftovers[: golden_size - len(golden_rows)]:
            golden_rows.append(_to_golden_row(r, f"defect_{r['gt_anomaly_type'].lower()}"))

    raw_path = os.path.join(output_dir, "raw_catalog.csv")
    golden_path = os.path.join(output_dir, "golden_eval_set.csv")
    ref_path = os.path.join(output_dir, "canonical_reference.csv")

    _write_csv(raw_path, catalog)
    _write_csv(golden_path, golden_rows)
    _write_csv(ref_path, canonical_ref)

    return {
        "raw_catalog": raw_path,
        "golden_eval_set": golden_path,
        "canonical_reference": ref_path,
    }


def _to_golden_row(rec: Dict[str, Any], eval_slice: str) -> Dict[str, Any]:
    return {
        "record_id": rec["record_id"],
        "eval_slice": eval_slice,
        "isrc": rec["isrc"],
        "track_title": rec["track_title"],
        "primary_artist": rec["primary_artist"],
        "primary_genre": rec["primary_genre"],
        "explicit_flag": rec["explicit_flag"],
        "territory_code": rec["territory_code"],
        "version_tag": rec["version_tag"],
        "expected_anomaly_type": rec["gt_anomaly_type"],
        "expected_is_defective": rec["gt_is_defective"],
        "expected_tier": rec["gt_expected_tier"],
        "label_rationale": rec["gt_notes"],
        "dual_labeled": (int(rec["record_id"].split("-")[1]) % 5 == 0),
    }


def _write_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate seeded DDEX-style music metadata & golden eval set.")
    parser.add_argument("--output-dir", default="data", help="Output directory for CSV files.")
    parser.add_argument("--catalog-size", type=int, default=config.CATALOG_SIZE)
    parser.add_argument("--golden-size", type=int, default=config.GOLDEN_EVAL_SIZE)
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    parser.add_argument("--public-seed-csv", default=None, help="Optional MusicBrainz/FMA CSV seed.")
    args = parser.parse_args()

    paths = generate_datasets(
        output_dir=args.output_dir,
        catalog_size=args.catalog_size,
        golden_size=args.golden_size,
        seed=args.seed,
        public_seed_csv=args.public_seed_csv,
    )
    print(json.dumps({"status": "ok", "generated": paths}, indent=2))


if __name__ == "__main__":
    main()
