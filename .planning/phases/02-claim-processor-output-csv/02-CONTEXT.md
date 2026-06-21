# Phase 2: Claim Processor & Output CSV - Context

**Gathered:** 2026-06-21
**Status:** Ready for planning

<domain>
## Phase Boundary

Wire the Phase 1 pipeline modules into a working end-to-end processor: read claims.csv, call the Claude API once per claim (all images batched), normalize the tool_use response, and write a valid output.csv with all 14 columns incrementally. No evaluation logic — that is Phase 3.

</domain>

<decisions>
## Implementation Decisions

### API Error Handling
- **D-01:** Retry transient errors (rate limits, timeouts) with exponential backoff: 1s → 2s → 4s, up to 3 attempts per claim.
- **D-02:** If all retries are exhausted, write a sentinel row with safe defaults: `claim_status=not_enough_information`, `evidence_standard_met=false`, `valid_image=false`, `severity=unknown`, `risk_flags=none`, `supporting_image_ids=none`, justification/reason fields include an error note. This keeps output.csv at exactly 44 rows (SUB-03).
- **D-03:** Use the anthropic SDK's `max_retries=0` and implement retry logic manually in the processor (exponential backoff + sentinel fallback).

### Response Normalization
- **D-04:** Coerce `evidence_standard_met` and `valid_image` silently: Python booleans, integers, and string variants ('True', 'TRUE', '1') all normalize to lowercase `'true'`/`'false'` before writing. Never fail on formatting noise.
- **D-05:** Any `issue_type` or `object_part` value not in the allowed enum list maps to `'unknown'` silently. No logging needed — the prompt already constrains these fields.
- **D-06:** VLM-returned `risk_flags` are filtered to the `VLM_FLAGS` frozenset (from `code/pipeline/risk_flags.py`) before merging with history-layer flags. Hallucinated flags are stripped silently.

### Progress & Logging
- **D-07:** Print one line per claim to stdout as it completes: row index, user_id, claim_status, elapsed time. Example: `[3/44] user_42 → supported (2.1s)`
- **D-08:** Write a structured JSONL log file alongside output.csv (default path: `output_log.jsonl` at repo root). Each line is one JSON object with: `row_index`, `user_id`, `claim_status`, `latency_ms`, `input_tokens`, `output_tokens`, `error` (null if successful). This feeds Phase 3 operational analysis (EVAL-05) without requiring a re-run.

### main.py Entry Point
- **D-09:** Accept two optional CLI flags only: `--input` (claims CSV path, defaults to `dataset/claims.csv` relative to repo root) and `--output` (output CSV path, defaults to `output.csv` at repo root). No other flags needed.
- **D-10:** `output.csv` and `output_log.jsonl` both default to the repo root (same directory as AGENTS.md), not `code/`.
- **D-11:** Auto-resume on startup: count the number of data rows already written to output.csv (excluding header) and skip that many claims rows. Re-running `python code/main.py` after a crash continues from where it left off with no extra flags.

### Claude's Discretion
- Exact format of the per-row stdout print line (row number, padding style, verdict color if any).
- Whether to flush stdout after each print or let buffering handle it.
- How to handle the case where output.csv exists but is corrupted or has unexpected columns — Claude may choose to warn and overwrite.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 1 Deliverables (import sources)
- `code/pipeline/data_loader.py` — `load_claims()`, `load_user_history()`, `load_evidence_requirements()`, `get_relevant_rules()`, `OUTPUT_COLUMNS` constant
- `code/pipeline/image_encoder.py` — `build_image_blocks()` for base64 content blocks with `[img_N]` labels
- `code/pipeline/risk_flags.py` — `get_history_risk_flags()`, `merge_risk_flags()`, `VLM_FLAGS` frozenset, `HISTORY_FLAGS` frozenset
- `code/pipeline/prompt_builder.py` — `build_system_prompt()`, `build_user_message()`, tool schema definition

### Requirements
- `.planning/REQUIREMENTS.md` — Phase 2 covers: PIPE-05, PIPE-07, OUT-01 through OUT-08. Phase 1 requirements (PIPE-01–04, PIPE-06, PIPE-08, PROMPT-01–07, RISK-01–04) are already implemented.

### Project Decisions
- `.planning/PROJECT.md` — architecture decisions: single Claude call per claim, claude-sonnet-4-6, tool_use with `tool_choice` forced, sequential with 1s delay, anthropic SDK only

### Dataset Schema
- `dataset/claims.csv` — 44 test rows; `image_paths` semicolon-separated relative paths from repo root
- `dataset/sample_claims.csv` — 20 labeled rows; ground truth for evaluating `supporting_image_ids` format (`img_1`, `img_2`, `img_3`)

### Prior Phase Context
- `.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md` — image ID convention (D-03/D-04), tool schema decisions, module structure

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `code/pipeline/data_loader.py` — `OUTPUT_COLUMNS` list is the authoritative 14-column order; use it directly for the CSV `DictWriter` fieldnames
- `code/pipeline/risk_flags.py` — `merge_risk_flags(history_flags, vlm_flags)` handles semicolon serialization and the "none" sentinel; do not re-implement
- `code/pipeline/prompt_builder.py` — `build_system_prompt()` and `build_user_message()` are ready to call; the tool schema for `submit_claim_verdict` is defined here

### Established Patterns
- anthropic SDK only — no LiteLLM, no LangChain, no OpenAI SDK
- `tool_choice={"type": "tool", "name": "submit_claim_verdict"}` forces structured JSON (PROMPT-01); parse `response.content[0].input` to get the verdict dict
- Incremental CSV writes: open output.csv in append mode after writing header; flush after each row (PIPE-07 + SUB-03 + auto-resume)
- All paths resolved from `Path(__file__).resolve().parents[N]` — never rely on CWD

### Integration Points
- `code/main.py` imports from `code.pipeline.*` — the subpackage `__init__.py` must expose the needed symbols or each module is imported directly
- `output_log.jsonl` is written alongside `output.csv` at repo root; Phase 3 evaluation script will read it for operational metrics (EVAL-05)

</code_context>

<specifics>
## Specific Ideas

- Auto-resume logic: on startup, if `output.csv` exists, count non-header rows with `sum(1 for _ in open(output_path)) - 1` and skip that many claims from `load_claims()`. Append to the existing file rather than overwriting.
- Per-row stdout format example: `[3/44] user_42 → supported (2.1s)` — row index, user_id, verdict, elapsed time
- JSONL log line example: `{"row_index": 3, "user_id": "user_42", "claim_status": "supported", "latency_ms": 2134, "input_tokens": 842, "output_tokens": 156, "error": null}`
- Exponential backoff sequence: sleep 1s after first failure, 2s after second, then write sentinel on third failure
- The `submit_claim_verdict` tool response is parsed from `response.content[0].input` (dict) after checking `response.stop_reason == "tool_use"`

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 2-claim-processor-output-csv*
*Context gathered: 2026-06-21*
