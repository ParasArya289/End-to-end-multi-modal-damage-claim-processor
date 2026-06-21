"""
code.main — End-to-end claim processor.

Wires the four Phase 1 pipeline modules into a sequential processor that:
  1. Reads all claims from claims.csv (or a custom --input path)
  2. Calls the Gemini API once per claim with all images batched
  3. Normalizes the structured JSON response
  4. Writes all rows incrementally to output.csv (with JSONL logging)

Supports auto-resume: if output.csv already contains N data rows, processing
starts from claim N+1 without any extra flags.

Usage:
  python code/main.py [--input dataset/claims.csv] [--output output.csv]
"""

import os
import sys
import csv
import json
import time
import argparse
from pathlib import Path

# Ensure the repo root is on sys.path so `code.pipeline` resolves when this
# file is executed directly as `python code/main.py` from any working directory.
_THIS_FILE = Path(__file__).resolve()
_REPO_ROOT_BOOTSTRAP = _THIS_FILE.parent.parent
if str(_REPO_ROOT_BOOTSTRAP) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT_BOOTSTRAP))

from google import genai
from google.genai import types as genai_types
from google.genai import errors as genai_errors
import httpx

from code.pipeline.data_loader import (
    load_claims,
    load_user_history,
    load_evidence_rules,
    get_relevant_rules,
    OUTPUT_COLUMNS,
)
from code.pipeline.prompt_builder import build_system_prompt, build_user_message, VERDICT_TOOL, ClaimVerdict
from code.pipeline.image_encoder import build_gemini_image_parts
from code.pipeline.risk_flags import get_history_risk_flags, merge_risk_flags, VLM_FLAGS

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# code/main.py lives at <repo-root>/code/main.py, so parent.parent = repo root
REPO_ROOT: Path = Path(__file__).resolve().parent.parent

MODEL: str = "gemini-2.0-flash"
MAX_TOKENS: int = 1024

# Exponential back-off delays in seconds between retry attempts (3 total attempts)
RETRY_DELAYS: list = [1, 2, 4]

_TRANSIENT_STATUS_CODES: frozenset = frozenset([408, 429, 500, 502, 503, 504])
TRANSIENT_ERRORS: tuple = (
    genai_errors.ClientError,
    genai_errors.ServerError,
    httpx.TimeoutException,
    httpx.ConnectError,
)

# Enum vocabularies for normalization (D-05)
ISSUE_TYPE_ENUM: set = {
    "dent", "scratch", "crack", "glass_shatter", "broken_part", "missing_part",
    "torn_packaging", "crushed_packaging", "water_damage", "stain", "none", "unknown",
}
SEVERITY_ENUM: set = {"none", "low", "medium", "high", "unknown"}
CLAIM_STATUS_ENUM: set = {"supported", "contradicted", "not_enough_information"}

# String values that coerce to True (D-04)
BOOL_TRUTHY: set = {"true", "1", "yes"}


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def count_existing_rows(output_path: Path) -> int:
    """Count the number of existing data rows (excluding header) in output_path.

    Used for auto-resume (D-11): returns how many claims have already been
    processed so the caller can skip them.

    - If the file does not exist: returns 0.
    - If the file is empty or contains only a header row: returns 0.
    - If the header row does not match OUTPUT_COLUMNS: prints a warning and
      returns 0 (causing main() to overwrite the file).

    Uses csv.reader so that rows with embedded newlines in quoted fields
    (e.g., multi-line chat transcripts in user_claim) are counted correctly
    as a single logical row rather than multiple physical lines.

    Args:
        output_path: Path to output.csv.

    Returns:
        Number of data rows already written (non-negative integer).
    """
    try:
        with open(output_path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            try:
                header = next(reader)
            except StopIteration:
                return 0
            if [col.strip() for col in header] != OUTPUT_COLUMNS:
                print(
                    "[WARNING] output.csv header mismatch — overwriting.",
                    flush=True,
                )
                return 0
            return sum(1 for _ in reader)
    except FileNotFoundError:
        return 0


def coerce_bool(value) -> str:
    """Normalize any bool-ish value to lowercase 'true' or 'false' (D-04).

    Handles: Python bool, int, or string variants ('True', 'TRUE', '1', 'yes').

    Args:
        value: The raw value to coerce.

    Returns:
        'true' or 'false' (lowercase strings).
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return "true" if value else "false"
    return "true" if str(value).strip().lower() in BOOL_TRUTHY else "false"


def coerce_enum(value: str, allowed: set, fallback: str = "unknown") -> str:
    """Normalize a string value to a member of the allowed set (D-05).

    Strips leading/trailing whitespace and lowercases the value.  If the
    result is not in the allowed set, returns the fallback string.

    Args:
        value: The raw value to coerce.
        allowed: The set of valid string values.
        fallback: The string to return when value is not in allowed.

    Returns:
        Normalized string in allowed, or fallback.
    """
    normalized = str(value).strip().lower()
    return normalized if normalized in allowed else fallback


def normalize_verdict(raw: dict, history_flags: list) -> dict:
    """Normalize a raw tool_use response dict into clean output column values.

    Applies all D-04/D-05/D-06 coercions:
    - coerce_bool for evidence_standard_met and valid_image
    - coerce_enum for issue_type, claim_status, severity
    - VLM_FLAGS filtering for risk_flags (strips hallucinated flags, D-06)
    - merge_risk_flags to combine VLM flags + history flags into semicolon string
    - Free-text passthrough for object_part (only "unknown" on empty/None)
    - List-to-semicolon joining for supporting_image_ids

    Args:
        raw: The dict from block.input (tool_use response).
        history_flags: Deterministic history flags from get_history_risk_flags().

    Returns:
        Dict with normalized values for all 10 VLM-derived OUTPUT_COLUMNS.
    """
    # Extract and filter VLM risk_flags to the closed vocabulary (D-06)
    raw_flags = raw.get("risk_flags", [])
    if isinstance(raw_flags, str):
        raw_flags = [f.strip() for f in raw_flags.split(";") if f.strip()]
    vlm_flags = [f for f in raw_flags if f in VLM_FLAGS]

    # Merge VLM flags with history flags into semicolon string
    risk_flags_str = merge_risk_flags(vlm_flags, history_flags)

    # supporting_image_ids: join list with ";", or "none" for empty
    raw_img_ids = raw.get("supporting_image_ids", [])
    if isinstance(raw_img_ids, list):
        supporting_image_ids = ";".join(raw_img_ids) if raw_img_ids else "none"
    else:
        supporting_image_ids = str(raw_img_ids).strip() or "none"

    # object_part: free-text passthrough, only "unknown" on empty/None (Pitfall 4)
    raw_object_part = raw.get("object_part", "")
    if raw_object_part is None:
        object_part = "unknown"
    else:
        object_part = str(raw_object_part).strip() or "unknown"

    return {
        "evidence_standard_met": coerce_bool(raw.get("evidence_standard_met", False)),
        "evidence_standard_met_reason": str(raw.get("evidence_standard_met_reason", "")).strip(),
        "risk_flags": risk_flags_str,
        "issue_type": coerce_enum(raw.get("issue_type", "unknown"), ISSUE_TYPE_ENUM),
        "object_part": object_part,
        "claim_status": coerce_enum(
            raw.get("claim_status", "not_enough_information"),
            CLAIM_STATUS_ENUM,
            fallback="not_enough_information",
        ),
        "claim_status_justification": str(raw.get("claim_status_justification", "")).strip(),
        "supporting_image_ids": supporting_image_ids,
        "valid_image": coerce_bool(raw.get("valid_image", False)),
        "severity": coerce_enum(raw.get("severity", "unknown"), SEVERITY_ENUM),
    }


def make_sentinel_row(error_msg: str) -> dict:
    """Return a safe-default output dict for a claim that failed all retries (D-02).

    Keeps output.csv at exactly N rows even when API calls fail.
    All VLM-derived fields contain safe, conservative defaults.

    Args:
        error_msg: A short description of the error to embed in reason/justification.

    Returns:
        Dict with all 10 VLM-derived output columns set to safe defaults.
    """
    return {
        "claim_status": "not_enough_information",
        "evidence_standard_met": "false",
        "evidence_standard_met_reason": f"API error after retries: {error_msg}",
        "valid_image": "false",
        "severity": "unknown",
        "risk_flags": "none",
        "issue_type": "unknown",
        "object_part": "unknown",
        "claim_status_justification": f"Processing failed: {error_msg}",
        "supporting_image_ids": "none",
    }


# ---------------------------------------------------------------------------
# API call with manual retry (D-01, D-02, D-03)
# ---------------------------------------------------------------------------

def call_gemini(
    client,
    claim_row: dict,
    history_row: dict,
    relevant_rules: list,
) -> tuple:
    """Call the Gemini API with retry logic and return the raw verdict dict.

    Attempts up to len(RETRY_DELAYS) times with exponential back-off on
    transient errors.  Non-transient errors (ClientError 400/403,
    ValueError) are re-raised immediately.

    The API call uses structured output via response_schema=ClaimVerdict so
    response.parsed is a validated ClaimVerdict instance on success. A
    ValueError is raised if response.parsed is None.

    Args:
        client: Initialized genai.Client instance.
        claim_row: A claim row dict from load_claims().
        history_row: The user's history row dict (may be {}).
        relevant_rules: Evidence rules filtered for this claim's claim_object.

    Returns:
        5-tuple: (raw_dict_or_None, latency_ms, error_or_None, input_tokens, output_tokens)
        - raw_dict_or_None: ClaimVerdict.model_dump() dict on success, None on failure.
        - latency_ms: Wall-clock time of the successful call in milliseconds, or 0.
        - error_or_None: None on success; string error description on failure.
        - input_tokens: Tokens consumed from the prompt, or 0.
        - output_tokens: Tokens generated in the response, or 0.
    """
    last_exc: Exception | None = None

    for attempt, delay in enumerate(RETRY_DELAYS):
        start = time.monotonic()
        try:
            image_parts = build_gemini_image_parts(claim_row.get("image_paths", ""))

            text_blocks = [b for b in build_user_message(claim_row, history_row, relevant_rules) if b.get("type") == "text"]
            text_parts = [genai_types.Part.from_text(text=b["text"]) for b in text_blocks]
            leading_parts = text_parts[:-1]
            tail_part = text_parts[-1]
            contents = leading_parts + image_parts + [tail_part]

            response = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=genai_types.GenerateContentConfig(
                    system_instruction=build_system_prompt(),
                    response_mime_type="application/json",
                    response_schema=ClaimVerdict,
                    max_output_tokens=MAX_TOKENS,
                ),
            )
            latency_ms = int((time.monotonic() - start) * 1000)

            if response.parsed is None:
                raise ValueError(f"Gemini returned no parsed output. text={response.text!r}")

            raw_dict = response.parsed.model_dump()
            input_tokens = response.usage_metadata.prompt_token_count or 0
            output_tokens = response.usage_metadata.candidates_token_count or 0
            return (raw_dict, latency_ms, None, input_tokens, output_tokens)

        except genai_errors.ClientError as exc:
            if exc.code in (400, 403):
                raise
            last_exc = exc
            if attempt < len(RETRY_DELAYS) - 1:
                time.sleep(delay)
        except (genai_errors.ServerError, httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < len(RETRY_DELAYS) - 1:
                time.sleep(delay)
        except ValueError:
            raise

    # All retries exhausted — return error tuple
    return (None, 0, str(last_exc), 0, 0)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Sequential claim processor: read claims, call API, write output.csv.

    Reads GOOGLE_API_KEY from environment (fails fast if absent).
    Supports --input and --output CLI flags (D-09).
    Auto-resumes from where it left off if output.csv already has rows (D-11).
    Writes one JSONL line per row to output_log.jsonl at repo root (D-08).
    """
    parser = argparse.ArgumentParser(
        description="Damage claim processor — reads claims CSV, calls Gemini API, writes output.csv"
    )
    parser.add_argument(
        "--input",
        default=str(REPO_ROOT / "dataset" / "claims.csv"),
        help="Path to claims CSV (default: dataset/claims.csv at repo root)",
    )
    parser.add_argument(
        "--output",
        default=str(REPO_ROOT / "output.csv"),
        help="Path to output CSV (default: output.csv at repo root)",
    )
    args = parser.parse_args()

    # Fail fast if API key is absent (T-02-02)
    if "GOOGLE_API_KEY" not in os.environ:
        print(
            "Error: GOOGLE_API_KEY environment variable is not set.",
            file=sys.stderr,
        )
        sys.exit(1)

    output_path = Path(args.output)
    log_path = REPO_ROOT / "output_log.jsonl"  # D-10: always at repo root

    # Load all data once
    claims = load_claims(args.input)
    history = load_user_history()
    rules = load_evidence_rules()
    total = len(claims)

    # Auto-resume: count already-written rows (D-11)
    resume_count = count_existing_rows(output_path)
    if resume_count > 0:
        print(f"[RESUME] Skipping {resume_count} already-processed rows.", flush=True)
    claims_to_process = claims[resume_count:]

    # Initialize the Gemini client (D-03)
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    # Open output files — context managers guarantee close() on any exit path
    csv_mode = "a" if resume_count > 0 else "w"
    with (
        open(output_path, csv_mode, newline="", encoding="utf-8") as csv_file,
        open(log_path, "a", encoding="utf-8") as jsonl_file,
    ):
        writer = csv.DictWriter(csv_file, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
        if resume_count == 0:
            writer.writeheader()

        try:
            for i, claim_row in enumerate(claims_to_process):
                row_index = resume_count + i + 1  # 1-based row index

                # Gather per-claim context
                user_id = claim_row["user_id"]
                history_row = history.get(user_id, {})
                history_flags = get_history_risk_flags(user_id, history)
                relevant_rules = get_relevant_rules(rules, claim_row["claim_object"])

                # Call API with retry (D-01/D-02/D-03)
                raw, latency_ms, error, input_tokens, output_tokens = call_gemini(
                    client, claim_row, history_row, relevant_rules
                )

                # Normalize response (or produce sentinel on failure)
                if error:
                    normalized = make_sentinel_row(error)
                    input_tokens = 0
                    output_tokens = 0
                else:
                    normalized = normalize_verdict(raw, history_flags)

                # Assemble the output row (preserve 4 original columns + 10 normalized)
                output_row = {
                    **{k: claim_row[k] for k in ["user_id", "image_paths", "user_claim", "claim_object"]},
                    **normalized,
                }

                # Write CSV row and flush immediately (PIPE-07, SUB-03)
                writer.writerow(output_row)
                csv_file.flush()

                # Write JSONL log line (D-08)
                log_entry = {
                    "row_index": row_index,
                    "user_id": user_id,
                    "claim_status": output_row["claim_status"],
                    "latency_ms": latency_ms,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "error": error,
                }
                jsonl_file.write(json.dumps(log_entry) + "\n")
                jsonl_file.flush()

                # Per-row stdout progress line (D-07)
                print(
                    f"[{row_index}/{total}] {user_id} -> {output_row['claim_status']}"
                    f" ({latency_ms / 1000:.1f}s)",
                    flush=True,
                )

                # 1s delay between rows, but not after the last row (PIPE-07)
                if i < len(claims_to_process) - 1:
                    time.sleep(1)

        except KeyboardInterrupt:
            print("\nInterrupted. Progress saved.", flush=True)
            sys.exit(0)
    # csv_file and jsonl_file are closed here unconditionally by context managers

    total_written = resume_count + len(claims_to_process)
    print(f"Done. Wrote {total_written} rows to {output_path}")


if __name__ == "__main__":
    main()
