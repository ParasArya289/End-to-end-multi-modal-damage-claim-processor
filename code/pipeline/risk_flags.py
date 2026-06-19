"""
code.pipeline.risk_flags — Two-layer risk-flag logic.

Layer 1 (deterministic Python, pre-VLM):
  Propagates user_history_risk and manual_review_required from user_history.csv.
  Runs BEFORE any VLM API call (RISK-01).

Layer 2 (VLM-assigned, image-grounded):
  Defines a closed vocabulary of image flags the VLM may return (RISK-02, RISK-04).
  The VLM assigns these; this module only defines the vocabulary.

Serializer:
  merge_risk_flags() joins both layers into a semicolon-delimited string with
  image-grounded flags first and history flags last (RISK-03).
  Empty flag set serializes to the literal string "none" (never an empty string).

No network calls. No anthropic import.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Layer 1: Deterministic history-layer flag vocabulary (RISK-01)
# ---------------------------------------------------------------------------

# Exactly two history-layer flags, deterministically derived from user_history.csv.
# These are NEVER assigned by the VLM; they are a Python-layer lookup.
HISTORY_FLAGS: frozenset[str] = frozenset({
    "user_history_risk",
    "manual_review_required",
})

# Canonical ordering for deterministic output when both history flags are present.
# user_history_risk always precedes manual_review_required.
_HISTORY_FLAGS_ORDER: list[str] = [
    "user_history_risk",
    "manual_review_required",
]

# ---------------------------------------------------------------------------
# Layer 2: VLM image-grounded flag vocabulary (RISK-02, RISK-04)
# ---------------------------------------------------------------------------

# Closed vocabulary of flags the VLM may assign based on visual evidence.
# text_instruction_present is required per RISK-04 (prompt injection detection).
# History-layer flags are explicitly excluded from this set.
VLM_FLAGS: frozenset[str] = frozenset({
    "blurry_image",
    "cropped_or_obstructed",
    "low_light_or_glare",
    "wrong_angle",
    "wrong_object",
    "wrong_object_part",
    "damage_not_visible",
    "claim_mismatch",
    "possible_manipulation",
    "non_original_image",
    "text_instruction_present",
})


# ---------------------------------------------------------------------------
# Layer 1 function: deterministic history-flag lookup (RISK-01)
# ---------------------------------------------------------------------------

def get_history_risk_flags(user_id: str, history: dict) -> list[str]:
    """Return deterministic history-layer risk flags for a user.

    Looks up the user's row in the pre-loaded history dict (keyed by user_id),
    reads the ``history_flags`` column, splits on ``";"``, and returns only
    values that are members of HISTORY_FLAGS.

    This function MUST be called before any VLM API call (RISK-01). It performs
    no network I/O and has no side effects.

    Ordering guarantee: ``user_history_risk`` always precedes
    ``manual_review_required`` when both are present — output is deterministic
    regardless of the order stored in the CSV.

    Args:
        user_id: The user identifier (e.g. "user_013").
        history: Dict returned by ``data_loader.load_user_history()``,
                 mapping user_id -> row dict.

    Returns:
        List of at most two strings from HISTORY_FLAGS, in canonical order.
        Returns [] for unknown user_id or when history_flags is "none".
    """
    row = history.get(user_id)
    if row is None:
        return []

    raw = row.get("history_flags", "none")
    # Split on semicolon, strip whitespace, drop empty and "none" sentinels.
    parts = {p.strip() for p in raw.split(";") if p.strip() and p.strip() != "none"}

    # Keep only HISTORY_FLAGS members, in canonical order.
    return [flag for flag in _HISTORY_FLAGS_ORDER if flag in parts]


# ---------------------------------------------------------------------------
# Serializer: merge_risk_flags (RISK-03)
# ---------------------------------------------------------------------------

def merge_risk_flags(vlm_flags: list[str], history_flags: list[str]) -> str:
    """Merge VLM image-grounded flags and history flags into a serialized string.

    Ordering contract (RISK-03 / Pitfall 9):
      - VLM image-grounded flags appear first (in the order provided).
      - History flags appear last (in the order provided).
    De-duplication: flags that appear in both layers are emitted once at the
    position of their first occurrence (which is always the VLM layer).
    Sentinel filtering: empty strings and the literal "none" are silently
    dropped from both input lists before processing.

    Args:
        vlm_flags: Image-grounded flags returned by the VLM (Layer 2).
        history_flags: Deterministic flags from get_history_risk_flags (Layer 1).

    Returns:
        Semicolon-joined string of unique, non-empty flags (image flags first,
        history flags last). Returns the literal string ``"none"`` when the
        combined, de-duplicated set is empty — NEVER returns an empty string.
    """
    seen: set[str] = set()
    result: list[str] = []

    for flag in list(vlm_flags) + list(history_flags):
        # Drop empty strings and "none" sentinels.
        cleaned = flag.strip() if isinstance(flag, str) else ""
        if not cleaned or cleaned == "none":
            continue
        # De-duplicate while preserving first-seen order.
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)

    return ";".join(result) if result else "none"
