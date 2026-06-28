---
phase: 02-claim-processor-output-csv
fixed_at: 2026-06-21T00:00:00Z
review_path: .planning/phases/02-claim-processor-output-csv/02-REVIEW.md
iteration: 1
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 02: Code Review Fix Report

**Fixed at:** 2026-06-21T00:00:00Z
**Source review:** .planning/phases/02-claim-processor-output-csv/02-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 8 (3 Critical + 5 Warning)
- Fixed: 8
- Skipped: 0

## Fixed Issues

### CR-01: Wrong `parents` depth in `test_risk_flags.py`

**Files modified:** `code/pipeline/tests/test_risk_flags.py`
**Commit:** be60889
**Applied fix:** Changed `parents[4]` to `parents[3]` on line 12. The file lives at `<repo>/code/pipeline/tests/test_risk_flags.py`, so `parents[3]` is the repo root. This was already committed before this fix session.

---

### CR-02: File handles leaked on unhandled exceptions in `main.py`

**Files modified:** `code/main.py`
**Commit:** d9114b3
**Applied fix:** Replaced bare `open()` calls and manual `close()` calls with a `with (...) as csv_file, ... as jsonl_file:` context manager block. Removed the `close()` calls from the `KeyboardInterrupt` handler (the context manager handles closing unconditionally). Added comment confirming files are closed at end of `with` block.

---

### CR-03: `count_existing_rows` overcounts on CSV rows with embedded newlines

**Files modified:** `code/main.py`
**Commit:** 83e38d4
**Applied fix:** Replaced the `text.splitlines()` approach with `csv.reader` opened with `newline=""`. The function now correctly counts logical rows by iterating the reader, handling RFC 4180 quoted fields with embedded `\n` as single rows. Also improved the header validation to use `col.strip()` instead of the fragile `strip().strip('"')` split approach.

---

### WR-01: Generic `except Exception` retries non-retryable `ValueError`

**Files modified:** `code/main.py`
**Commit:** b800f62
**Applied fix:** Added `ValueError` to the non-retryable re-raise group: `except (anthropic.BadRequestError, anthropic.AuthenticationError, ValueError): raise`. Removed the bare `except Exception` block entirely. A consistently malformed model response (wrong `stop_reason`) now fails immediately on first attempt rather than wasting three retry attempts.

---

### WR-02: Unsanitized fields injected into model prompt

**Files modified:** `code/pipeline/prompt_builder.py`
**Commit:** e0bf606
**Applied fix:** Applied `_sanitise_field()` to `hist_flags` (line 286) and `claim_object` (line 305) before they are interpolated into the prompt. Both are externally sourced from CSV files and could contain markdown heading characters (`#`) that would confuse the model's parsing of the structured prompt.

---

### WR-03: Tool schema permits history flags but post-processing silently drops them

**Files modified:** `code/pipeline/prompt_builder.py`
**Commit:** e8af7b2
**Applied fix:** Changed `VERDICT_TOOL` schema `risk_flags` items enum from `_ALL_RISK_FLAGS_LIST` to `_VLM_FLAGS_LIST`. The model is now explicitly constrained to return only VLM-assignable flags; history flags (`user_history_risk`, `manual_review_required`) are no longer offered as valid choices in the schema, eliminating the schema/post-processing mismatch.

---

### WR-04: String branch of `risk_flags` in `normalize_verdict` is untested

**Files modified:** `code/pipeline/tests/test_claim_processor.py`
**Commit:** 006c50f
**Applied fix:** Added `test_risk_flags_as_semicolon_string_parsed` to `TestNormalizeVerdict`. The test passes a semicolon-delimited string `"blurry_image;hallucinated_xyz"` as `risk_flags`, then asserts that the valid flag `blurry_image` appears in the result and the hallucinated flag `hallucinated_xyz` is filtered out. This exercises both the string-splitting branch (line 183-184 of main.py) and the VLM_FLAGS filter.

---

### WR-05: Extremely narrow `anthropic` SDK pin

**Files modified:** `code/requirements.txt`
**Commit:** bbca604
**Applied fix:** Changed `anthropic>=0.28.0,<0.29` to `anthropic>=0.28.0,<1.0`. This allows any compatible minor version while staying within the stable major version boundary, preventing pip resolution failures in environments with newer SDK versions.

---

## Test Results

All 128 tests pass after fixes (127 pre-existing + 1 new WR-04 test):

```
128 passed in 0.40s
```

---

_Fixed: 2026-06-21T00:00:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
