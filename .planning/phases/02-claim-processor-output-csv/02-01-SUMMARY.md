---
phase: 02-claim-processor-output-csv
plan: "01"
subsystem: claim-processor
tags: [api-integration, csv-output, retry-logic, normalization, auto-resume]
dependency_graph:
  requires:
    - 01-data-pipeline-prompt-engine (data_loader, prompt_builder, risk_flags, image_encoder)
  provides:
    - code/main.py (end-to-end claim processor)
    - output.csv (44-row predictions at runtime)
    - output_log.jsonl (per-row operational log at runtime)
  affects:
    - 02-02 (unit tests will import helpers from code/main.py)
    - 03-evaluation (evaluation reads output.csv and output_log.jsonl)
tech_stack:
  added: []
  patterns:
    - csv.DictWriter with extrasaction='ignore' for incremental append writes
    - Manual exponential backoff with TRANSIENT_ERRORS tuple
    - tool_use block extraction from response.content using next()
    - sys.path bootstrap for running as script or module
key_files:
  created:
    - code/main.py
  modified: []
decisions:
  - "OverloadedError not in SDK 0.28.1; used getattr fallback with _NeverOverloaded placeholder to keep TRANSIENT_ERRORS tuple at 5 entries"
  - "sys.path bootstrap added so file runs as both `python code/main.py` and `python -m code.main`"
metrics:
  duration: "5 minutes"
  completed: "2026-06-21"
  tasks_completed: 2
  tasks_total: 2
  files_changed: 1
---

# Phase 2 Plan 1: Claim Processor (code/main.py) Summary

**One-liner:** Sequential Claude API processor with exponential backoff, bool/enum normalization, VLM flag filtering, and incremental CSV+JSONL writes with auto-resume.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Helper functions — count_existing_rows, coerce_bool, coerce_enum, normalize_verdict, make_sentinel_row | 0e6723a | code/main.py |
| 2 | call_claude, main entry point with auto-resume loop | 9f5a1c0 | code/main.py |

## What Was Built

`code/main.py` (470 lines) is the complete end-to-end sequential claim processor:

**Helper functions (Task 1):**
- `count_existing_rows(output_path)` — counts data rows (excluding header) for auto-resume; validates header against OUTPUT_COLUMNS, warns and returns 0 on mismatch (D-11)
- `coerce_bool(value)` — normalizes Python bool/int/string variants to lowercase "true"/"false" (D-04)
- `coerce_enum(value, allowed, fallback)` — strips, lowercases, checks allowed set, returns fallback on miss (D-05)
- `normalize_verdict(raw, history_flags)` — filters VLM_FLAGS hallucinations, merges history flags via merge_risk_flags(), coerces all fields, free-text passthrough for object_part (D-04/D-05/D-06)
- `make_sentinel_row(error_msg)` — safe defaults dict for exhausted-retry rows; keeps output.csv at exactly N rows (D-02)

**API layer (Task 2):**
- `call_claude(client, claim_row, history_row, relevant_rules)` — 3-attempt exponential backoff (1s/2s/4s) on TRANSIENT_ERRORS; forced tool_choice; returns 5-tuple (raw_dict, latency_ms, error, input_tokens, output_tokens) (D-01/D-02/D-03)

**Entry point (Task 2):**
- `main()` — argparse with --input/--output; ANTHROPIC_API_KEY fail-fast; auto-resume; csv.DictWriter in append/write mode; JSONL always append; 1s inter-row delay; KeyboardInterrupt saves progress

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] anthropic.OverloadedError missing in SDK 0.28.1**
- **Found during:** Task 1 (first run of verification assertions)
- **Issue:** The plan specified `anthropic.OverloadedError` in TRANSIENT_ERRORS but `requirements.txt` pins `anthropic<0.29` (version 0.28.1 installed). This class does not exist in 0.28.1.
- **Fix:** Added `_NeverOverloaded` placeholder class and `getattr(anthropic, "OverloadedError", _NeverOverloaded)` so the TRANSIENT_ERRORS tuple still has 5 entries and will correctly catch OverloadedError if the SDK is ever upgraded.
- **Files modified:** code/main.py
- **Commit:** 0e6723a

**2. [Rule 1 - Bug] sys.path bootstrap needed for direct script execution**
- **Found during:** Task 2 (running `python3 code/main.py --help`)
- **Issue:** When executed as `python code/main.py`, Python can't resolve `code.pipeline` imports because the repo root isn't on sys.path and `code` collides with Python's built-in `code` module.
- **Fix:** Added 4-line sys.path bootstrap at module start that inserts `_THIS_FILE.parent.parent` (repo root) into sys.path before any package imports. Module invocation (`python -m code.main`) continues to work as before.
- **Files modified:** code/main.py
- **Commit:** 9f5a1c0

## Known Stubs

None — all functions are fully implemented.

## Threat Flags

| Flag | File | Description |
|------|------|-------------|
| threat_flag: mitigated T-02-02 | code/main.py | ANTHROPIC_API_KEY read only from os.environ; sys.exit(1) with stderr if absent; key never logged |
| threat_flag: mitigated T-02-03 | code/main.py | 3-attempt backoff on TRANSIENT_ERRORS; sentinel row on exhaustion; BadRequestError/AuthenticationError not retried |
| threat_flag: mitigated T-02-04 | code/main.py | count_existing_rows validates header against OUTPUT_COLUMNS; warns and returns 0 on mismatch |

## Self-Check: PASSED

- code/main.py exists (470 lines)
- Commit 0e6723a exists (Task 1)
- Commit 9f5a1c0 exists (Task 2)
