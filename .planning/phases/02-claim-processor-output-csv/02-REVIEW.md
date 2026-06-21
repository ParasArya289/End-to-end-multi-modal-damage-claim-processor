---
phase: 02-claim-processor-output-csv
reviewed: 2026-06-21T00:00:00Z
depth: standard
files_reviewed: 19
files_reviewed_list:
  - .gitignore
  - code/__init__.py
  - code/main.py
  - code/pipeline/__init__.py
  - code/pipeline/data_loader.py
  - code/pipeline/image_encoder.py
  - code/pipeline/prompt_builder.py
  - code/pipeline/risk_flags.py
  - code/pipeline/tests/__init__.py
  - code/pipeline/tests/conftest.py
  - code/pipeline/tests/test_claim_processor.py
  - code/pipeline/tests/test_data_loader.py
  - code/pipeline/tests/test_image_encoder_task1.py
  - code/pipeline/tests/test_image_encoder_task2.py
  - code/pipeline/tests/test_prompt_builder.py
  - code/pipeline/tests/test_risk_flags.py
  - code/requirements.txt
  - dataset/sample_claims.csv
  - pytest.ini
findings:
  critical: 3
  warning: 5
  info: 3
  total: 11
status: issues_found
---

# Phase 02: Code Review Report

**Reviewed:** 2026-06-21T00:00:00Z
**Depth:** standard
**Files Reviewed:** 19
**Status:** issues_found

## Summary

The four pipeline modules (`data_loader`, `image_encoder`, `prompt_builder`, `risk_flags`) are well-structured, clearly documented, and largely correct. Test coverage is thorough for the happy path. Three critical defects were found: a wrong `parents[4]` depth in `test_risk_flags.py` that resolves sys.path to the parent of the repo root rather than the repo root itself, a file-handle leak in `main.py` caused by the absence of a `finally` block or context manager around the two opened file handles, and a naive line-count in `count_existing_rows` that breaks when CSV field values contain embedded newlines — causing silent auto-resume overcounting and skipping of unprocessed claims. Five warnings cover a catch-all `except Exception` that retries non-retryable format errors, unsanitized user-controlled fields injected into the model prompt, a tool schema/post-processing mismatch for history flags in `risk_flags`, the unexercised string-branch in `normalize_verdict`, and an extremely narrow SDK pin. Three informational items round out the report.

## Critical Issues

### CR-01: Wrong `parents` depth in `test_risk_flags.py` — sys.path points above repo root

**File:** `code/pipeline/tests/test_risk_flags.py:12`

**Issue:** `REPO_ROOT = Path(__file__).resolve().parents[4]` computes the *parent of the repo root*, not the repo root itself. The file lives at `<repo>/code/pipeline/tests/test_risk_flags.py`, so the correct depth chain is:
- `parents[0]` = `code/pipeline/tests`
- `parents[1]` = `code/pipeline`
- `parents[2]` = `code`
- `parents[3]` = repo root (correct)
- `parents[4]` = *parent directory of the repo* (WRONG)

The sys.path insert therefore targets a directory that does not contain the `code` package. The tests currently pass only because `conftest.py` (which correctly uses `parents[3]`) runs first and installs the right path. If this file is ever run in isolation — `pytest code/pipeline/tests/test_risk_flags.py` — without `conftest.py` running, all imports fail. Every other path computation in this codebase uses `parents[3]` for this relative position; `parents[4]` is the sole inconsistency.

**Fix:**
```python
# line 12 in test_risk_flags.py
REPO_ROOT = Path(__file__).resolve().parents[3]  # was parents[4]
```

---

### CR-02: File handles leaked on unhandled exceptions in `main.py`

**File:** `code/main.py:391-463`

**Issue:** `csv_file` and `jsonl_file` are opened at lines 391 and 397 with bare `open()` calls outside any `with` block. The `try` at line 399 catches only `KeyboardInterrupt`; it has no `finally` clause. If any unhandled exception propagates out of the processing loop (e.g., `KeyError` accessing `claim_row["user_id"]`, `OSError` on a full disk during `csv_file.flush()`, or an unexpected exception in `build_user_message`), the `close()` calls at lines 462-463 are never reached. On CPython the OS eventually reclaims the descriptors via GC finalization, but the unflushed write buffer for `csv_file` may be silently lost, producing a truncated `output.csv`. On Windows the open handles prevent external access to the file.

**Fix:** Wrap both file opens in a context manager so `close()` is guaranteed:
```python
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
            # ... existing loop body ...
            pass
    except KeyboardInterrupt:
        print("\nInterrupted. Progress saved.", flush=True)
        sys.exit(0)
# csv_file and jsonl_file are closed here unconditionally
```

---

### CR-03: `count_existing_rows` overcounts on CSV rows with embedded newlines — silent auto-resume data loss

**File:** `code/main.py:111-124`

**Issue:** `count_existing_rows` reads the output file as raw text and counts non-blank physical lines using `text.splitlines()`. However, the Python `csv.writer` correctly RFC 4180-quotes fields that contain literal `\n` characters, producing a multi-line physical representation for a single logical row. When read back via `splitlines()`, each embedded newline produces an extra counted line, so the computed `resume_count` is higher than the actual row count.

The `user_claim` column contains verbatim customer/support conversation transcripts. Any transcript containing a literal newline (common in multi-line chat exports) triggers this bug. The result is that `claims[resume_count:]` skips too many entries, leaving those claims permanently absent from `output.csv` with no warning or error. This is a silent data-loss path.

**Fix:** Parse using `csv.reader` instead of raw line counting:
```python
def count_existing_rows(output_path: Path) -> int:
    try:
        with open(output_path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            try:
                header = next(reader)
            except StopIteration:
                return 0
            if [col.strip() for col in header] != OUTPUT_COLUMNS:
                print("[WARNING] output.csv header mismatch — overwriting.", flush=True)
                return 0
            return sum(1 for _ in reader)
    except FileNotFoundError:
        return 0
```

---

## Warnings

### WR-01: Generic `except Exception` retries non-retryable format errors in `call_claude`

**File:** `code/main.py:323-327`

**Issue:** After the `except TRANSIENT_ERRORS` handler and the `except (BadRequestError, AuthenticationError)` re-raise, a bare `except Exception` block catches everything else, sleeps, and retries. This includes the `ValueError` raised at line 306 when the model response lacks a `tool_use` block (`stop_reason != "tool_use"`). A consistently malformed model response will never improve on retry — the code wastes all three retry attempts (burning up to 7 seconds of sleep and 3x token cost) before falling back to a sentinel row. It also swallows legitimate programming errors like `AttributeError` or `TypeError` that should surface immediately.

**Fix:** Re-raise `ValueError` with the non-retryable group, or break without sleeping:
```python
except (anthropic.BadRequestError, anthropic.AuthenticationError, ValueError):
    raise
```
Then remove the bare `except Exception` block, or narrow it to only the specific exceptions that are known transient-but-not-caught-above.

---

### WR-02: Multiple user-controlled CSV fields injected unsanitized into the model prompt

**File:** `code/pipeline/prompt_builder.py:282-294`

**Issue:** `_sanitise_field()` is applied to `history_summary` (line 287) and `user_claim` (line 304), but the following fields are interpolated verbatim with no sanitization:
- `hist_flags` (line 286 / 294) — raw `history_flags` column value from `user_history.csv`
- `past`, `accepted`, `rejected`, `last_90` (lines 282-285 / 292-293) — numeric history columns
- `claim_object` (line 305 / 308) — the claim object type from `claims.csv`
- `r['requirement_id']`, `r['minimum_image_evidence']`, `r['applies_to']` (lines 316-318) — evidence requirement fields

All of these come from CSV files that are technically external data. Any of them containing markdown heading characters (`#`) or prompt-injection patterns would bypass the sanitizer. This is especially relevant for `hist_flags` which is a free-form text column.

**Fix:** Apply `_sanitise_field()` consistently to all string fields sourced from CSV before interpolation:
```python
hist_flags   = _sanitise_field(history_row.get("history_flags", "none"))
claim_object = _sanitise_field(claim_row.get("claim_object", ""))
```

---

### WR-03: Tool schema permits history flags in `risk_flags`, but post-processing silently drops them

**File:** `code/pipeline/prompt_builder.py:178` and `code/main.py:185`

**Issue:** The `VERDICT_TOOL` schema (line 178) uses `_ALL_RISK_FLAGS_LIST` as the enum for `risk_flags` items, which includes the history-layer flags `user_history_risk` and `manual_review_required`. The VLM is explicitly told it *may* return these values. However, `normalize_verdict` in `main.py` filters VLM flags against `VLM_FLAGS` only (line 185), so any history flag the model assigns is silently dropped — never appearing in the merged output. The system prompt partially guards against this with the note "History flags (set by the system, not you)", but the schema permitting them creates an inconsistency that can cause silent under-reporting of risk.

**Fix:** Remove history flags from the tool schema enum:
```python
"items": {
    "type": "string",
    "enum": _VLM_FLAGS_LIST,  # was _ALL_RISK_FLAGS_LIST
},
```

---

### WR-04: String branch of `risk_flags` in `normalize_verdict` is untested

**File:** `code/main.py:183-184` / `code/pipeline/tests/test_claim_processor.py` (gap)

**Issue:** `normalize_verdict` contains an explicit branch for when the VLM returns `risk_flags` as a semicolon-delimited string rather than a list:
```python
if isinstance(raw_flags, str):
    raw_flags = [f.strip() for f in raw_flags.split(";") if f.strip()]
```
Every `TestNormalizeVerdict` test passes `risk_flags` as a list or relies on the default `[]`. The string branch has zero test coverage. If the SDK or tool-use response format ever delivers `risk_flags` as a string, the split-on-semicolon logic executes with no validation that it is correct. A schema change delivering comma-separated flags instead would silently pass the entire string as a single entry through VLM_FLAGS filtering (and drop it), producing `"none"` for all risk flags.

**Fix:** Add a test:
```python
def test_risk_flags_as_semicolon_string_parsed(self):
    """Guards line 183-184: string risk_flags is split on semicolon."""
    raw = _make_raw(risk_flags="blurry_image;hallucinated_xyz")
    result = normalize_verdict(raw, history_flags=[])
    assert "blurry_image" in result["risk_flags"]
    assert "hallucinated_xyz" not in result["risk_flags"]
```

---

### WR-05: Extremely narrow `anthropic` SDK pin will break in most fresh environments

**File:** `code/requirements.txt:1`

**Issue:** `anthropic>=0.28.0,<0.29` restricts the SDK to a single minor version. The `anthropic` SDK releases multiple minor versions per month; any environment where `pip` has already resolved to `0.29.x` or later will fail to install. The `getattr(anthropic, "OverloadedError", _NeverOverloaded)` guard in `main.py` (lines 63-70) was added precisely because the SDK API changes across minor versions, yet the pin prevents benefiting from those improvements. In a hackathon evaluation context where the evaluator's environment may have a newer SDK, this becomes a deployment blocker.

**Fix:**
```
anthropic>=0.28.0,<1.0
```
Widen to the next major version boundary, which preserves stability while permitting minor-version upgrades.

---

## Info

### IN-01: Wrong `parents` depth in `test_risk_flags.py` also places a redundant sys.path guard

**File:** `code/pipeline/tests/test_risk_flags.py:12-14`

**Issue:** Even after correcting `parents[4]` to `parents[3]`, the explicit `REPO_ROOT` / sys.path insertion block in this test file is redundant because `conftest.py` already performs the same insertion for all tests in the `tests/` directory. The two guards are not harmful, but the duplication adds maintenance overhead and was the source of the off-by-one that created CR-01.

**Fix:** Remove lines 11-14 of `test_risk_flags.py` entirely and rely solely on `conftest.py`.

---

### IN-02: `output.csv` and `output_log.jsonl` are not excluded from `.gitignore`

**File:** `.gitignore`

**Issue:** The `.gitignore` excludes `.env`, caches, and build artifacts, but not the runtime output files `output.csv` and `output_log.jsonl`. A developer running the pipeline locally and then committing will accidentally version these generated files, which may contain large base64-embedded content (via the JSONL log) or personal data from the claims dataset.

**Fix:**
```
output.csv
output_log.jsonl
```
Add both lines to `.gitignore`.

---

### IN-03: `test_five_rows` in `TestCountExistingRows` cannot detect the CR-03 embedded-newline bug

**File:** `code/pipeline/tests/test_claim_processor.py:223-228`

**Issue:** `test_five_rows` uses `["v"] * len(OUTPUT_COLUMNS)` for every data row — all single-character values, no commas, no quotes, no newlines. This dataset cannot trigger the overcounting bug described in CR-03 and will continue to pass against both the broken and fixed implementation, providing false confidence.

**Fix:** Add a companion test that exercises embedded newlines in a field value:
```python
def test_rows_with_embedded_newline_in_field(self, tmp_path):
    """Guards CR-03: a row whose field contains a newline is counted as one row."""
    p = tmp_path / "output.csv"
    row = list(OUTPUT_COLUMNS)  # placeholder values equal to column names
    row[2] = "Line1\nLine2"     # user_claim with embedded newline
    with open(p, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(OUTPUT_COLUMNS)
        writer.writerow(row)
    assert count_existing_rows(p) == 1
```

---

_Reviewed: 2026-06-21T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
