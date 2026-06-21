---
phase: 02-claim-processor-output-csv
reviewed: 2026-06-21T00:00:00Z
depth: standard
files_reviewed: 2
files_reviewed_list:
  - code/main.py
  - code/pipeline/tests/test_claim_processor.py
findings:
  critical: 2
  warning: 4
  info: 2
  total: 8
status: issues_found
---

# Phase 02: Code Review Report

**Reviewed:** 2026-06-21
**Depth:** standard
**Files Reviewed:** 2
**Status:** issues_found

## Summary

Reviewed `code/main.py` (end-to-end claim processor) and `code/pipeline/tests/test_claim_processor.py` (unit tests for helper functions), including cross-referencing the four pipeline modules they depend on: `data_loader`, `risk_flags`, `prompt_builder`, and (by inference) `image_encoder`.

The core normalization logic (`coerce_bool`, `coerce_enum`, `normalize_verdict`, `make_sentinel_row`) is well-structured and correctly implemented. Two blocking defects were found: a brittle row-counting function that overcounts when CSV data fields contain embedded newlines (causing incorrect auto-resume offsets and potential row duplication), and a file-handle leak when any unexpected exception escapes the main processing loop. Four warnings cover a retry scope that swallows non-transient API format errors into expensive multi-retry paths, a tool-schema vs. post-processing inconsistency for risk_flags, and two test coverage gaps in the test suite.

---

## Critical Issues

### CR-01: `count_existing_rows` Overcounts on CSV Rows with Embedded Newlines

**File:** `code/main.py:111-124`

**Issue:** `count_existing_rows` reads the entire file as text and counts lines with `str.splitlines()`. The Python `csv.writer` correctly RFC-4180-quotes fields containing newlines with double-quotes and embedded `\n`. When read back via `splitlines()`, those embedded newlines produce extra lines, so each such row is counted as two (or more) lines rather than one. The computed `resume_count` is therefore higher than the real row count, causing `claims[resume_count:]` (line 381) to skip too many claims — silently omitting claims from output entirely, or producing an output with fewer rows than the input dataset. This is a data-loss risk that cannot be detected from the output alone.

Confirmed by reproduction:
```
# one data row with embedded newline in user_claim
text.splitlines() -> 3 lines (header + 2 partial lines)
count_existing_rows returns 2, but actual data rows = 1
```

Real-world trigger: any `user_claim` transcript containing a newline character.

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
            header = [col.strip() for col in header]
            if header != OUTPUT_COLUMNS:
                print("[WARNING] output.csv header mismatch — overwriting.", flush=True)
                return 0
            return sum(1 for _ in reader)
    except FileNotFoundError:
        return 0
```

### CR-02: File Handles Leaked on Unexpected Exceptions in Main Loop

**File:** `code/main.py:391-463`

**Issue:** `csv_file` and `jsonl_file` are opened at lines 391 and 397 with bare `open()` calls. The `try` block at line 399 only handles `KeyboardInterrupt`; all other exceptions (e.g., `KeyError` from a malformed `claim_row`, `OSError` from a full disk, `ValueError` from a missing column) propagate out of the `try/except` and bypass the `close()` calls at lines 462-463. This leaves both file handles open until CPython's garbage collector finalizes them — which in practice means the output CSV may not be fully flushed to disk and the JSONL log may be silently truncated. On non-CPython implementations (PyPy, Jython), there is no reference-counting guarantee and the handles may never be closed within the process lifetime.

**Fix:** Use context managers (the pattern the rest of the codebase uses for file I/O):
```python
with (
    open(output_path, csv_mode, newline="", encoding="utf-8") as csv_file,
    open(log_path, "a", encoding="utf-8") as jsonl_file,
):
    writer = csv.DictWriter(csv_file, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
    if resume_count == 0:
        writer.writeheader()
    try:
        for i, claim_row in enumerate(claims_to_process):
            ...
    except KeyboardInterrupt:
        print("\nInterrupted. Progress saved.", flush=True)
        sys.exit(0)
```
The `KeyboardInterrupt` handler no longer needs manual `close()` calls since the `with` block's `__exit__` is invoked even on exception.

---

## Warnings

### WR-01: Non-Transient API Errors (`ValueError` from Missing `tool_use`) Are Silently Retried

**File:** `code/main.py:314-327`

**Issue:** The `call_claude` retry loop has three `except` clauses: one for `TRANSIENT_ERRORS`, one for `(BadRequestError, AuthenticationError)` (re-raised immediately), and a catch-all `except Exception` that also sleeps and retries. A `ValueError` raised on line 307 (`"Expected tool_use response, got stop_reason=..."`) indicates the API returned a structurally valid response but without the expected tool-use block. This is not a transient network condition — it reflects an API behavior that is unlikely to resolve on retry. By catching it in the `except Exception` branch, the code makes up to 3 API calls (paying tokens each time) for every claim where the model fails to invoke the tool. Over 44 claims this can waste significant API budget. The intent of the two-tier catch was to distinguish transient from fatal errors, but the catch-all undermines that intent.

**Fix:** Re-raise `ValueError` immediately alongside `BadRequestError` and `AuthenticationError`:
```python
except (anthropic.BadRequestError, anthropic.AuthenticationError, ValueError):
    raise
```
Or log and break out of the retry loop without sleeping:
```python
except ValueError:
    last_exc = exc
    break  # format error — no point retrying
```

### WR-02: Tool Schema Allows History Flags in `risk_flags` Enum but Post-Processing Strips Them

**File:** `code/pipeline/prompt_builder.py:175-183` and `code/main.py:185`

**Issue:** The `VERDICT_TOOL` schema at `prompt_builder.py:178` uses `_ALL_RISK_FLAGS_LIST` as the enum for `risk_flags` items, which includes the history flags `user_history_risk` and `manual_review_required`. The VLM is therefore explicitly told it may return these values. However, `normalize_verdict` at `main.py:185` filters VLM flags through `VLM_FLAGS` only — any history flag the VLM returns is silently dropped. The system prompt at `prompt_builder.py:131` tells the VLM "History flags (set by the system, not you): user_history_risk, manual_review_required", which partially guards against this, but the schema still permits them. If the VLM assigns `user_history_risk` as a visual flag, it is silently discarded rather than flagged or logged. This inconsistency may cause silent under-reporting of risk flags in the output.

**Fix:** Remove history flags from the tool schema enum so the schema and post-processing are consistent:
```python
"items": {
    "type": "string",
    "enum": _VLM_FLAGS_LIST,  # not _ALL_RISK_FLAGS_LIST
},
```

### WR-03: `normalize_verdict` String `risk_flags` Branch Has No Test Coverage

**File:** `code/pipeline/tests/test_claim_processor.py` (missing test), `code/main.py:183-184`

**Issue:** `normalize_verdict` contains a branch (lines 183-184) that handles the case where the VLM returns `risk_flags` as a semicolon-delimited string instead of a list:
```python
if isinstance(raw_flags, str):
    raw_flags = [f.strip() for f in raw_flags.split(";") if f.strip()]
```
Every test in `TestNormalizeVerdict` passes `risk_flags` as a list (or relies on the default `[]`). The string path is completely untested. If the Anthropic SDK or a future schema change causes `block.input["risk_flags"]` to be a string, the filtering step that follows (`[f for f in raw_flags if f in VLM_FLAGS]`) would silently strip all flags if the string happens to contain comma-separated rather than semicolon-separated values (since the split is hard-coded to `";"`).

**Fix:** Add a test:
```python
def test_risk_flags_as_string_parsed(self):
    """Guards line 183-184: string risk_flags split on semicolon."""
    raw = _make_raw(risk_flags="blurry_image;hallucinated_xyz")
    result = normalize_verdict(raw, history_flags=[])
    assert "blurry_image" in result["risk_flags"]
    assert "hallucinated_xyz" not in result["risk_flags"]
```

### WR-04: `count_existing_rows` Row-Counting Bug Is Not Caught by `test_five_rows`

**File:** `code/pipeline/tests/test_claim_processor.py:223-228`

**Issue:** `test_five_rows` constructs data rows as `["v"] * len(OUTPUT_COLUMNS)` — every field is the single character `"v"`, with no embedded newlines, commas, or quotes. This dataset cannot expose the embedded-newline overcounting bug described in CR-01. The test provides false confidence: it passes even against the broken implementation and would continue to pass after any fix.

**Fix:** Add a test that exercises a row where one field contains an embedded newline:
```python
def test_rows_with_embedded_newlines(self, tmp_path):
    """Guards CR-01: row count is correct even when fields contain newlines."""
    p = tmp_path / "output.csv"
    # user_claim may legitimately contain newlines
    row = ["u1", "img1.jpg", "Line1\nLine2", "car"] + ["v"] * (len(OUTPUT_COLUMNS) - 4)
    self._write_csv(p, [OUTPUT_COLUMNS, row])
    assert count_existing_rows(p) == 1
```
Note: `_write_csv` uses `csv.writer` which will quote the embedded newline correctly; the test validates that `count_existing_rows` reads it back correctly.

---

## Info

### IN-01: Magic Number `1` Seconds Inter-Row Sleep Has No Named Constant

**File:** `code/main.py:454`

**Issue:** `time.sleep(1)` appears inline with the comment `# 1s delay between rows`. This value is referenced in comments at line 453 but has no named constant, making it invisible at a glance and easy to forget when adjusting rate limits. The `RETRY_DELAYS` list already uses a named list for similar timing constants.

**Fix:**
```python
INTER_ROW_DELAY_S: float = 1.0  # rate-limit headroom between API calls

# ... in the loop:
if i < len(claims_to_process) - 1:
    time.sleep(INTER_ROW_DELAY_S)
```

### IN-02: `coerce_bool` Does Not Handle `None` Input

**File:** `code/main.py:127-142`

**Issue:** `coerce_bool` checks `isinstance(value, bool)` first (correctly short-circuits `True`/`False`), then `isinstance(value, int)`, then falls through to `str(value).strip().lower()`. If `value` is `None`, `str(None)` is `"none"` which is not in `BOOL_TRUTHY`, so it returns `"false"`. This is the conservative-safe behavior and not a correctness bug, but it is undocumented and not tested. A caller passing `None` for `evidence_standard_met` gets `"false"` silently rather than an error or a logged warning, which could mask a missing field in the VLM response.

**Fix:** Either document this behavior explicitly in the docstring, or add an explicit `None` check:
```python
if value is None:
    return "false"
```
Add a test: `assert coerce_bool(None) == "false"`.

---

_Reviewed: 2026-06-21_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
