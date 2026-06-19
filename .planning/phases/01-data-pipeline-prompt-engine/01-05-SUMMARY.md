---
plan: 01-05
phase: 01-data-pipeline-prompt-engine
status: complete
completed: 2026-06-19
key-files:
  created:
    - code/pipeline/tests/conftest.py
    - code/pipeline/tests/test_data_loader.py
    - code/pipeline/tests/test_image_encoder_task1.py
    - code/pipeline/tests/test_image_encoder_task2.py
    - code/pipeline/tests/test_risk_flags.py
    - code/pipeline/tests/test_prompt_builder.py
requirements-covered:
  - PIPE-01
  - PIPE-02
  - PIPE-03
  - PIPE-04
  - PIPE-06
  - PIPE-07
  - PIPE-08
  - PROMPT-01
  - PROMPT-02
  - PROMPT-03
  - PROMPT-04
  - PROMPT-05
  - PROMPT-06
  - PROMPT-07
  - RISK-01
  - RISK-02
  - RISK-03
  - RISK-04
---

## Summary

Completed the pytest suite for all four Phase 1 modules. 81 tests pass from repo root with no API calls.

## What Was Built

### Task 1: Test package scaffold and conftest

- `code/pipeline/tests/__init__.py` — empty package marker (existed from Wave 1)
- `code/pipeline/tests/conftest.py` — inserts repo root onto sys.path via `parents[3]` so `code.pipeline` imports resolve from any invocation directory

### Task 2: Tests for data_loader, image_encoder, risk_flags

Tests created by Wave 1 executor agents:
- `test_image_encoder_task1.py` (10 tests) — encode_image shape, image_id, media_type detection
- `test_image_encoder_task2.py` (12 tests) — build_image_blocks 6-block output, [img_N] labels, semicolon parsing
- `test_risk_flags.py` — HISTORY_FLAGS, VLM_FLAGS vocabulary, get_history_risk_flags known values, merge_risk_flags serializer and `none` fallback

Additional test added this plan:
- `test_data_loader.py` (10 tests) — load_claims() count (44), load_evidence_rules() count (11), load_user_history() 47-user dict, get_relevant_rules car filter exclusion, OUTPUT_COLUMNS count and order (SC1, SC3)

### Task 3: Tests for prompt_builder + full-suite green gate

- `test_prompt_builder.py` (24 tests) — system prompt contents, INOCULATION_SECTION independence, VERDICT_TOOL schema validation, build_user_message block ordering and content (SC4, SC5)

## Verification

```
python3 -m pytest code/pipeline/tests/ -q
81 passed in 0.08s
```

### Phase 1 Success Criteria Coverage

| SC | Description | Test |
|----|-------------|------|
| SC1 | Load all CSVs, correct counts | test_data_loader::test_load_claims_count, test_load_evidence_rules_count |
| SC2 | Encoder returns base64 blocks + labeled IDs | test_image_encoder_task1, test_image_encoder_task2 |
| SC3 | get_relevant_rules('car') excludes laptop/package | test_data_loader::test_get_relevant_rules_car_excludes_laptop_and_package |
| SC4 | build_system_prompt has inoculation + enum defs | test_prompt_builder::TestSystemPrompt |
| SC5 | build_user_message ordered content list | test_prompt_builder::TestBuildUserMessage |

## Deviations

- Wave 1 agents already created test_image_encoder_task1.py and test_image_encoder_task2.py (split by task). These were merged into the suite unchanged.
- Wave 1 agent (risk_flags) also created test_risk_flags.py. Kept as-is.
- This plan added conftest.py, test_data_loader.py, and test_prompt_builder.py to complete coverage.

## Self-Check: PASSED
