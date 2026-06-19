---
plan: 01-04
phase: 01-data-pipeline-prompt-engine
status: complete
completed: 2026-06-19
key-files:
  created:
    - code/pipeline/prompt_builder.py
requirements-covered:
  - PROMPT-01
  - PROMPT-02
  - PROMPT-03
  - PROMPT-04
  - PROMPT-05
  - PROMPT-06
  - PROMPT-07
  - PIPE-07
  - PIPE-08
---

## Summary

Implemented `code/pipeline/prompt_builder.py` — the system prompt composer, forced-tool-choice schema, and per-claim user message builder.

## What Was Built

### Task 1: build_system_prompt + INOCULATION_SECTION + VERDICT_TOOL

- `INOCULATION_SECTION` constant holds the verbatim D-08 inoculation text as a separately importable, independently testable string (D-09).
- `build_system_prompt()` composes a professional system prompt containing: role framing, visual-grounding rule (PROMPT-03), the inoculation section as a distinct labeled block (PROMPT-02), severity definitions distinguishing `none` (no damage visible) from `unknown` (cannot assess due to image quality) (PROMPT-04), non-English transcript handling with English output requirement (PIPE-08), and full enum definitions for all constrained fields (claim_status, severity, issue_type, risk_flags).
- `VERDICT_TOOL` dict covers all 10 model-produced fields with correct enum constraints, `name == "submit_claim_verdict"`, ready for Anthropic `tool_choice` forced use (PROMPT-01, PROMPT-07).

### Task 2: build_user_message

- `build_user_message(claim_row, history_row, relevant_rules, dataset_dir)` returns content blocks in the LOCKED order: history context → evidence rules → labeled images → task instruction.
- History section frames risk flags as context, not a verdict override (PROMPT-06). Handles unknown users (empty history_row) gracefully.
- Evidence rules section accepts pre-filtered rules (from `get_relevant_rules`) so only `all` + `claim_object`-specific rules appear — no cross-object leakage (PROMPT-05).
- Image blocks delegate to `build_image_blocks()` for base64 encoding and `[img_N]` label pairs.
- Final block is a task instruction directing the model to call `submit_claim_verdict`.

## Verification

Both plan verification commands passed:
- Task 1: inoculation constant present and substring of system prompt; claim_status/severity enums correct; all 10 required fields in VERDICT_TOOL.
- Task 2: ≥4 blocks; first block text; at least one image block; no cross-object rule leakage for car claims; last block contains 'submit_claim_verdict'.

## Deviations

None. Implementation followed the plan exactly.

## Self-Check: PASSED
