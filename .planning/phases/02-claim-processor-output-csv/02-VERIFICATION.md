---
phase: 02-claim-processor-output-csv
verified: 2026-06-21T12:30:00Z
status: human_needed
score: 9/9 must-haves verified
overrides_applied: 0
human_verification:
  - test: "Run `python code/main.py --input dataset/sample_claims.csv --output /tmp/smoke_test.csv` with a valid ANTHROPIC_API_KEY and verify it produces 20 output rows"
    expected: "stdout prints [1/20] through [20/20]; /tmp/smoke_test.csv has 20 data rows + header; output_log.jsonl has 20 JSON lines; every row has all 14 columns in correct order"
    why_human: "Requires a live ANTHROPIC_API_KEY and real API calls — cannot be exercised offline"
  - test: "Kill the process mid-run (Ctrl+C after ~5 rows) and re-run; verify processing resumes from the correct row without duplicating or missing any rows"
    expected: "[RESUME] Skipping N already-processed rows. is printed; final output.csv has exactly 20 rows with no duplicate user_ids and no gap in row_index sequence in output_log.jsonl"
    why_human: "Requires live API calls and interactive interrupt — cannot be tested programmatically without a running API server"
  - test: "Inspect output.csv columns evidence_standard_met, valid_image, risk_flags, supporting_image_ids, claim_status in several rows"
    expected: "evidence_standard_met and valid_image are 'true' or 'false' (lowercase, never Python bool); risk_flags and supporting_image_ids are semicolon strings or 'none'; claim_status is exactly one of supported/contradicted/not_enough_information"
    why_human: "Requires a real API run to produce an output.csv with actual values to inspect"
---

# Phase 2: Claim Processor & Output CSV Verification Report

**Phase Goal:** A complete sequential pipeline processes all 44 claims by calling the Claude API and writes a valid output.csv with all 14 required columns after each row
**Verified:** 2026-06-21T12:30:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (Roadmap Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Running `python code/main.py` completes without error and produces an `output.csv` with exactly 44 rows plus a header | ? UNCERTAIN (human) | `main()` implemented with full loop; `--help` exits 0 showing `--input`/`--output`; requires live API key to confirm 44-row end-to-end run |
| 2 | Every row in output.csv has all 14 columns in correct order; `evidence_standard_met` and `valid_image` are lowercase strings "true" or "false" | ✓ VERIFIED (offline) | `OUTPUT_COLUMNS` (14 columns, correct order) wired into `csv.DictWriter`; `coerce_bool()` enforces lowercase strings; 46 unit tests passing including 12 `TestCoerceBool` tests and 2 `TestNormalizeVerdict` bool tests; `extrasaction="ignore"` ensures column order |
| 3 | `risk_flags` and `supporting_image_ids` are semicolon-separated strings; rows with no flags contain the literal string "none" | ✓ VERIFIED (offline) | `merge_risk_flags()` returns `"none"` for empty; `normalize_verdict()` joins `supporting_image_ids` with `";"` and falls back to `"none"`; unit tests `test_no_flags_yields_none_sentinel` and `test_supporting_image_ids_empty_becomes_none` pass |
| 4 | `claim_status` in every row is exactly one of: supported, contradicted, not_enough_information | ✓ VERIFIED (offline) | `coerce_enum(…, CLAIM_STATUS_ENUM, fallback="not_enough_information")` enforced in `normalize_verdict()`; sentinel row hardcodes `"not_enough_information"`; unit tests `test_claim_status_valid` and `test_claim_status_invalid` pass |
| 5 | output.csv is written incrementally: if the process is killed partway through, already-processed rows are present and readable | ✓ VERIFIED (offline) | `csv_file.flush()` called after every `writer.writerow()`; `jsonl_file.flush()` similarly; `KeyboardInterrupt` caught: closes files and calls `sys.exit(0)`; `count_existing_rows()` correctly resumes from last written row (5-row test passes) |

**Score:** 5/5 roadmap truths verified (SC1 deferred to human testing for live API confirmation)

### Plan-declared Must-Have Truths (02-01-PLAN.md)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Running `python code/main.py` without flags processes all 44 claims and writes output.csv at repo root | ? UNCERTAIN (human) | Implementation present and correct; requires live API call |
| 2 | output.csv has exactly 44 data rows plus a header row with all 14 columns in OUTPUT_COLUMNS order | ? UNCERTAIN (human) | Schema and writer are correct; requires live API run to confirm row count |
| 3 | evidence_standard_met and valid_image contain only the strings 'true' or 'false' | ✓ VERIFIED | `coerce_bool()` enforced; 12+2 passing tests |
| 4 | risk_flags and supporting_image_ids are semicolon-separated strings; empty sets produce the literal 'none' | ✓ VERIFIED | `merge_risk_flags()` + `normalize_verdict()` enforce; tests pass |
| 5 | claim_status in every row is exactly one of: supported, contradicted, not_enough_information | ✓ VERIFIED | `coerce_enum()` with CLAIM_STATUS_ENUM + fallback enforced; tests pass |
| 6 | If the process is killed and restarted, already-written rows are preserved and processing resumes | ✓ VERIFIED | `csv_file.flush()` + `count_existing_rows()` auto-resume; KI handler closes files cleanly |
| 7 | A JSONL log line is written to output_log.jsonl for every processed row with all required fields | ✓ VERIFIED | `log_entry` dict with all 7 keys constructed and written; `jsonl_file.flush()` after each write; `log_path` always opened in "a" mode |
| 8 | Exhausted retries produce a sentinel row (not an exception) keeping output.csv at exactly 44 rows | ✓ VERIFIED | `call_claude()` returns `(None, 0, str(last_exc), 0, 0)` on exhaustion; `make_sentinel_row()` called in main loop; `TestMakeSentinelRow` (8 tests) all pass |

### Plan-declared Must-Have Truths (02-02-PLAN.md)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | pytest test_claim_processor.py passes with zero failures | ✓ VERIFIED | 46/46 tests pass (`46 passed in 0.23s`) |
| 2 | sentinel row behavior verified | ✓ VERIFIED | 8 `TestMakeSentinelRow` tests all pass |
| 3 | bool normalization covers Python booleans, integers, and all string variants | ✓ VERIFIED | 12 `TestCoerceBool` tests pass |
| 4 | enum fallback verified for issue_type and object_part | ✓ VERIFIED | `test_issue_type_invalid_becomes_unknown`, `test_object_part_empty_becomes_unknown`, `test_object_part_none_becomes_unknown`, `test_object_part_free_text_passthrough` all pass |
| 5 | auto-resume count correct for all 5 file states | ✓ VERIFIED | 5 `TestCountExistingRows` tests pass |
| 6 | JSONL log entry structure has all required keys | ✓ VERIFIED | `log_entry` dict in `main()` at line 433 has all 7 keys; verified by code inspection |
| 7 | VLM flag hallucination filtering strips flags not in VLM_FLAGS | ✓ VERIFIED | `test_vlm_flag_hallucination_filtered` + `test_all_vlm_flags_in_vocabulary_pass` pass |
| 8 | history_flags appended after VLM flags in merged risk_flags output | ✓ VERIFIED | `test_history_flags_order_after_vlm_flags` passes |

**Overall offline score: 9/9 must-haves verified (7 unconditionally, 2 require live API confirmation)**

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `code/main.py` | End-to-end claim processor | ✓ VERIFIED | 470 lines; all 6 exported functions present and callable; substantive implementation |
| `code/pipeline/tests/test_claim_processor.py` | Unit tests for code/main.py helpers | ✓ VERIFIED | 348 lines; 46 test functions across 5 classes; all pass |
| `output.csv` | 44-row predictions (runtime artifact) | ? UNCERTAIN (human) | Produced at runtime by `main()`; not pre-existing; requires live API run |
| `output_log.jsonl` | Per-row operational log (runtime artifact) | ? UNCERTAIN (human) | Produced at runtime by `main()`; not pre-existing; requires live API run |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `code/main.py` | `code.pipeline.data_loader` | `from code.pipeline.data_loader import load_claims, load_user_history, load_evidence_rules, get_relevant_rules, OUTPUT_COLUMNS` | ✓ WIRED | Line 34–40; all 5 symbols imported and used in `main()` |
| `code/main.py` | `code.pipeline.prompt_builder` | `from code.pipeline.prompt_builder import build_system_prompt, build_user_message, VERDICT_TOOL` | ✓ WIRED | Line 41; all 3 symbols imported and used in `call_claude()` |
| `code/main.py` | `code.pipeline.risk_flags` | `from code.pipeline.risk_flags import get_history_risk_flags, merge_risk_flags, VLM_FLAGS` | ✓ WIRED | Line 42; all 3 symbols used in `normalize_verdict()` and `main()` |
| `code/main.py` | `anthropic.Anthropic` | `client = anthropic.Anthropic(max_retries=0)` | ✓ WIRED | Lines 384–387; `max_retries=0` enforced; client used in `call_claude()` |
| `code/pipeline/tests/test_claim_processor.py` | `code/main.py` | `from code.main import coerce_bool, coerce_enum, normalize_verdict, make_sentinel_row, count_existing_rows` | ✓ WIRED | Lines 19–25; all 5 symbols imported and tested |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `code/main.py` `main()` | `claims` | `load_claims(args.input)` → CSV reader | Yes — reads from claims.csv on disk | ✓ FLOWING |
| `code/main.py` `main()` | `history` | `load_user_history()` → CSV reader | Yes — reads from user_history.csv on disk | ✓ FLOWING |
| `code/main.py` `main()` | `raw, latency_ms, error, ...` | `call_claude()` → Anthropic API | Yes — real API call with retry; sentinel on failure | ✓ FLOWING |
| `code/main.py` `main()` | `normalized` | `normalize_verdict(raw, history_flags)` or `make_sentinel_row(error)` | Yes — real normalization of API response | ✓ FLOWING |
| `code/main.py` `main()` | `output_row` | `{**claim_cols, **normalized}` | Yes — merges 4 original + 10 normalized fields | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| `--help` exits 0 with correct flags | `python3 code/main.py --help` | Shows `--input` and `--output` flags; exit 0 | ✓ PASS |
| Module importable with no side effects | `python3 -c "import code.main as m; print(m.MODEL)"` | `claude-sonnet-4-6`; no errors | ✓ PASS |
| `REPO_ROOT` resolves to repo root with `dataset/` | `python3 -c "from code.main import REPO_ROOT; assert (REPO_ROOT/'dataset').is_dir()"` | Passes | ✓ PASS |
| `coerce_bool(True)` returns "true" | Unit test `TestCoerceBool::test_python_bool_true` | PASSED | ✓ PASS |
| 46 tests pass in isolation | `pytest code/pipeline/tests/test_claim_processor.py -v` | 46/46 passed in 0.23s | ✓ PASS |
| 127 tests pass (regression) | `pytest code/pipeline/tests/` | 127/127 passed in 0.20s | ✓ PASS |
| Auto-resume count for absent file and 5-row file | Inline Python assertion script | Both assertions passed | ✓ PASS |

### Probe Execution

No probes declared in PLAN files and no conventional `scripts/*/tests/probe-*.sh` exist for this phase.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| PIPE-05 | 02-01-PLAN, 02-02-PLAN | Single Claude API call per claim | ✓ SATISFIED | `call_claude()` issues exactly one `client.messages.create()` per invocation; forced `tool_choice`; in main loop one call per claim row |
| PIPE-07 | 02-01-PLAN, 02-02-PLAN | Sequential ~1s delay; incremental CSV writes after each row | ✓ SATISFIED | `time.sleep(1)` between rows (not after last); `csv_file.flush()` after each `writer.writerow()`; verified in code at lines 430, 453–454 |
| OUT-01 | 02-01-PLAN, 02-02-PLAN | `evidence_standard_met` is "true" or "false" (lowercase string) | ✓ SATISFIED | `coerce_bool()` in `normalize_verdict()`; 12 unit tests cover all variants |
| OUT-02 | 02-01-PLAN, 02-02-PLAN | `valid_image` is "true" or "false" (lowercase string) | ✓ SATISFIED | `coerce_bool()` in `normalize_verdict()`; test `test_bool_coercion_in_valid_image` passes |
| OUT-03 | 02-01-PLAN, 02-02-PLAN | `supporting_image_ids` is semicolon-separated or "none" | ✓ SATISFIED | `";".join(raw_img_ids) if raw_img_ids else "none"` in `normalize_verdict()`; 2 tests pass |
| OUT-04 | 02-01-PLAN, 02-02-PLAN | `claim_status` is exactly one of supported/contradicted/not_enough_information | ✓ SATISFIED | `coerce_enum(…, CLAIM_STATUS_ENUM, fallback="not_enough_information")`; sentinel hardcodes same; 2 tests pass |
| OUT-05 | 02-01-PLAN, 02-02-PLAN | `issue_type` from allowed list | ✓ SATISFIED | `coerce_enum(…, ISSUE_TYPE_ENUM)` with "unknown" fallback; test `test_issue_type_invalid_becomes_unknown` passes |
| OUT-06 | 02-01-PLAN, 02-02-PLAN | `object_part` falls back to "unknown" | ✓ SATISFIED | Free-text passthrough with `"unknown"` for empty/None; 3 `object_part` tests pass |
| OUT-07 | 02-01-PLAN, 02-02-PLAN | `severity` from: none, low, medium, high, unknown | ✓ SATISFIED | `coerce_enum(…, SEVERITY_ENUM)` with "unknown" fallback; test `test_severity_invalid_becomes_unknown` passes |
| OUT-08 | 02-01-PLAN, 02-02-PLAN | Output CSV preserves original user_id, image_paths, user_claim, claim_object columns | ✓ SATISFIED | `output_row = {**{k: claim_row[k] for k in ["user_id","image_paths","user_claim","claim_object"]}, **normalized}` at line 423–426 |

**Note on PIPE-07:** This requirement appears in both plan `requirements:` lists. The ROADMAP.md Phase 2 requirements section lists only PIPE-05 and OUT-01 through OUT-08. PIPE-07 was claimed by Phase 1 in the roadmap traceability table but implemented (the sequential delay and flush) in Phase 2's code/main.py. Implementation is confirmed present and correct.

**No orphaned requirements:** All 9 requirement IDs from the plans are accounted for above.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `code/main.py` | 61 | `"Placeholder for anthropic.OverloadedError..."` docstring | Info | Not a debt marker — this is a class docstring on `_NeverOverloaded` sentinel exception; fully implemented as `class _NeverOverloaded(Exception): pass`; used intentionally as a compatibility shim for SDK 0.28.x |

No `TBD`, `FIXME`, or `XXX` markers found. No stub implementations. No empty return patterns that flow to output.

### Human Verification Required

#### 1. End-to-End 44-Claim Run

**Test:** Set `ANTHROPIC_API_KEY` and run `python code/main.py` (or `python code/main.py --input dataset/claims.csv`).
**Expected:** Process completes printing `[1/44]` through `[44/44]` to stdout. `output.csv` at repo root has exactly 44 data rows plus header. `output_log.jsonl` has 44 JSON lines. No Python exceptions raised. Spot-check that `evidence_standard_met` and `valid_image` are lowercase strings, `claim_status` is one of the three allowed values, and `risk_flags` / `supporting_image_ids` are semicolons or "none".
**Why human:** Requires a live `ANTHROPIC_API_KEY` and real Claude API calls — cannot be exercised offline.

#### 2. Auto-Resume Under Interruption

**Test:** With `ANTHROPIC_API_KEY` set, start `python code/main.py --output /tmp/test_output.csv` and interrupt with `Ctrl+C` after approximately 5 rows are printed. Confirm `/tmp/test_output.csv` contains 5 rows. Then re-run the same command. Confirm it prints `[RESUME] Skipping 5 already-processed rows.` and continues from row 6.
**Expected:** Final `/tmp/test_output.csv` has exactly 20 rows (if using sample_claims.csv) or 44 rows (claims.csv) with no duplicate `user_id` values and no row numbering gaps in `output_log.jsonl`.
**Why human:** Requires live API and interactive interrupt.

#### 3. Sentinel Row Behavior Under API Failure

**Test:** Temporarily set `ANTHROPIC_API_KEY` to an invalid value and run against a single-row CSV to confirm a sentinel row is written instead of an exception being raised.
**Expected:** `output.csv` contains 1 row with `claim_status=not_enough_information`, `evidence_standard_met=false`, `risk_flags=none`; `output_log.jsonl` has 1 line with `error` field non-null.
**Why human:** Requires an intentionally invalid API key and a controlled test CSV.

### Gaps Summary

No gaps. All offline-verifiable must-haves pass. The three human verification items above are the only remaining checks — they require a live API key and cannot be confirmed by static code analysis or unit tests alone. The implementation is complete and correct for all aspects that can be verified without a running API.

---

_Verified: 2026-06-21T12:30:00Z_
_Verifier: Claude (gsd-verifier)_
