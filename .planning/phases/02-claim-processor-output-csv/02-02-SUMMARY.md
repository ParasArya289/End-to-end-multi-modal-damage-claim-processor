---
phase: 02-claim-processor-output-csv
plan: "02"
subsystem: claim-processor-tests
tags: [testing, normalization, unit-tests, auto-resume, sentinel-row]
dependency_graph:
  requires:
    - 02-01 (code/main.py with coerce_bool, coerce_enum, normalize_verdict, make_sentinel_row, count_existing_rows)
    - 01-data-pipeline-prompt-engine (risk_flags.VLM_FLAGS, data_loader.OUTPUT_COLUMNS)
  provides:
    - code/pipeline/tests/test_claim_processor.py (46 unit tests for code/main.py helpers)
  affects:
    - 03-evaluation (test suite confirms normalization behavior before evaluation phase)
tech_stack:
  added: []
  patterns:
    - pytest class-based test organization with shared _make_raw() fixture helper
    - tmp_path fixture for isolated filesystem tests (count_existing_rows)
    - pytest fixture with @pytest.fixture on sentinel row for TestMakeSentinelRow
key_files:
  created:
    - code/pipeline/tests/test_claim_processor.py
  modified: []
decisions:
  - "Added 2 extra TestNormalizeVerdict tests beyond plan minimum: test_history_flags_order_after_vlm_flags (RISK-03 ordering) and test_all_vlm_flags_in_vocabulary_pass (exhaustive VLM vocabulary coverage)"
  - "Used module-level _make_raw() helper (not pytest fixture) to allow keyword-override pattern without fixture coupling"
metrics:
  duration: "3 minutes"
  completed: "2026-06-21"
  tasks_completed: 1
  tasks_total: 1
  files_changed: 1
---

# Phase 2 Plan 2: Claim Processor Unit Tests Summary

**One-liner:** 46-test pytest suite covering all code/main.py helper functions — bool/enum normalization, sentinel row defaults, auto-resume row counting, and VLM flag filtering with hallucination rejection.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Write test_claim_processor.py covering all helper functions | d4f5f8d | code/pipeline/tests/test_claim_processor.py |

## What Was Built

`code/pipeline/tests/test_claim_processor.py` (348 lines, 46 test functions across 5 test classes):

**TestCoerceBool (12 tests):** Guards D-04. Covers Python `True`/`False` objects, integer `1`/`0`, and all string variants: `"True"`, `"true"`, `"TRUE"`, `"1"`, `"False"`, `"FALSE"`, `"0"`, and unrecognized strings.

**TestCoerceEnum (6 tests):** Guards D-05. Covers valid value passthrough, case-insensitive matching (`"DENT"` -> `"dent"`), invalid value fallback to default `"unknown"`, custom fallback override, `claim_status` valid path, and `claim_status` invalid path with `"not_enough_information"` fallback.

**TestMakeSentinelRow (8 tests):** Guards D-02. Verifies all 6 safe-default fields (`claim_status`, `evidence_standard_met`, `valid_image`, `severity`, `risk_flags`, `supporting_image_ids`) and that the error message is embedded in both `evidence_standard_met_reason` and `claim_status_justification`.

**TestCountExistingRows (5 tests):** Guards D-11 + Pitfall 2. Uses `tmp_path` for isolation. Covers: absent file returns 0, empty file returns 0, header-only file returns 0, header + 5 data rows returns 5, wrong-column header returns 0 (triggering overwrite on resume).

**TestNormalizeVerdict (15 tests):** Guards D-04/D-05/D-06. Covers: bool coercion for `evidence_standard_met` and `valid_image`, VLM flag hallucination filtering (strips flags not in VLM_FLAGS), valid VLM flags pass through, history flags appear in output, VLM flags ordered before history flags (RISK-03), `object_part` free-text passthrough (Pitfall 4), `object_part` empty/None -> `"unknown"`, `supporting_image_ids` list join with `";"`, empty list -> `"none"`, `issue_type` invalid -> `"unknown"`, `severity` invalid -> `"unknown"`, all 11 VLM_FLAGS members pass the filter, and empty flags + no history -> `"none"`.

**Combined regression check:** All 127 tests pass (81 Phase 1 + 46 new, zero regressions).

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written.

### Extra Tests Added (beyond plan minimum)

**1. test_history_flags_order_after_vlm_flags**
- Rationale: RISK-03 requires VLM flags to precede history flags in merged output. The plan listed 12 required TestNormalizeVerdict tests but omitted this ordering assertion. Added as it directly validates the merge contract.

**2. test_all_vlm_flags_in_vocabulary_pass**
- Rationale: Comprehensive coverage that ALL 11 VLM_FLAGS members survive the D-06 filter (not just "blurry_image"). Complements the hallucination test.

**3. test_no_flags_yields_none_sentinel**
- Rationale: Verifies the `merge_risk_flags()` contract: empty VLM + empty history -> literal `"none"` (never empty string). Directly guards OUT-03.

## Known Stubs

None — all test assertions are fully implemented against live function behavior.

## Threat Flags

None — test file only; no new network endpoints, auth paths, file access beyond tmp_path, or schema changes.

## Self-Check: PASSED

- code/pipeline/tests/test_claim_processor.py exists (348 lines, 46 tests)
- Commit d4f5f8d exists
- 127/127 tests pass (81 Phase 1 + 46 new)
- 46 tests collected (above 12 minimum)
- TestCoerceBool, TestCoerceEnum, TestMakeSentinelRow, TestCountExistingRows, TestNormalizeVerdict each runnable in isolation
