"""
code.pipeline.data_loader — CSV loaders, evidence rule filter, and output column constant.

All paths are resolved relative to the repo root (parents[2] of this file), so the
module is correct whether called from repo root, code/, or any sub-directory.
"""

import csv
from pathlib import Path

# ---------------------------------------------------------------------------
# Canonical output column order (PIPE-01 schema source of truth).
# Consumed by Phase 2 CSV writer and Phase 3 evaluator — do not reorder.
# ---------------------------------------------------------------------------
OUTPUT_COLUMNS = [
    "user_id",
    "image_paths",
    "user_claim",
    "claim_object",
    "evidence_standard_met",
    "evidence_standard_met_reason",
    "risk_flags",
    "issue_type",
    "object_part",
    "claim_status",
    "claim_status_justification",
    "supporting_image_ids",
    "valid_image",
    "severity",
]

# ---------------------------------------------------------------------------
# Dataset directory — derived from this file's location so it is correct
# regardless of the working directory.  data_loader.py lives at:
#   <repo-root>/code/pipeline/data_loader.py
# Therefore repo root is parents[2] and dataset/ is at parents[2] / "dataset".
# ---------------------------------------------------------------------------
_THIS_FILE = Path(__file__).resolve()
DATASET_DIR: Path = _THIS_FILE.parents[2] / "dataset"

_DEFAULT_CLAIMS = DATASET_DIR / "claims.csv"
_DEFAULT_USER_HISTORY = DATASET_DIR / "user_history.csv"
_DEFAULT_EVIDENCE_REQUIREMENTS = DATASET_DIR / "evidence_requirements.csv"


def load_claims(path: Path | str | None = None) -> list[dict]:
    """Return a list of row dicts from claims.csv.

    Args:
        path: Optional override path to claims CSV. Defaults to dataset/claims.csv
              relative to the repo root.

    Returns:
        List of dicts with keys: user_id, image_paths, user_claim, claim_object.
        Expected to yield 44 rows from the standard dataset.
    """
    resolved = Path(path) if path is not None else _DEFAULT_CLAIMS
    try:
        with open(resolved, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            return list(reader)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"load_claims: dataset file not found at {resolved}. "
            "Check DATASET_DIR or pass an explicit path."
        ) from exc


def load_user_history(path: Path | str | None = None) -> dict:
    """Return a dict keyed by user_id from user_history.csv for O(1) lookup.

    Args:
        path: Optional override path to user history CSV.

    Returns:
        Dict mapping user_id -> row dict. Includes all history columns.
    """
    resolved = Path(path) if path is not None else _DEFAULT_USER_HISTORY
    try:
        with open(resolved, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            result: dict = {}
            for row in reader:
                uid = row["user_id"]
                if uid in result:
                    raise ValueError(
                        f"Duplicate user_id {uid!r} in {resolved}. "
                        "History file must have unique user_id values."
                    )
                result[uid] = row
            return result
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"load_user_history: dataset file not found at {resolved}. "
            "Check DATASET_DIR or pass an explicit path."
        ) from exc


def load_evidence_rules(path: Path | str | None = None) -> list[dict]:
    """Return a list of all evidence requirement row dicts.

    Args:
        path: Optional override path to evidence requirements CSV.

    Returns:
        List of dicts with keys: requirement_id, claim_object, applies_to,
        minimum_image_evidence. Expected to yield 11 rows.
    """
    resolved = Path(path) if path is not None else _DEFAULT_EVIDENCE_REQUIREMENTS
    try:
        with open(resolved, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            return list(reader)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"load_evidence_rules: dataset file not found at {resolved}. "
            "Check DATASET_DIR or pass an explicit path."
        ) from exc


def get_relevant_rules(rules: list[dict], claim_object: str) -> list[dict]:
    """Filter evidence rules to those applicable to a given claim object.

    Returns only rules where claim_object is "all" (universal) or matches the
    provided claim_object exactly.  Rules for other object types (e.g., laptop
    or package rules when processing a car claim) are excluded.

    Args:
        rules: Full list of rule dicts as returned by load_evidence_rules().
        claim_object: The claim_object value from the claim row (e.g., "car").

    Returns:
        Subset of rules where r["claim_object"] in ("all", claim_object).
    """
    return [
        r for r in rules
        if r["claim_object"] in ("all", claim_object)
    ]
