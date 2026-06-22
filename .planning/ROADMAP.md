# Roadmap: Multi-Modal Evidence Review

## Overview

Three tightly scoped phases transform a blank repo into a fully evaluable hackathon submission. Phase 1 builds the data loading and prompt infrastructure (no API calls). Phase 2 wires it into a working end-to-end pipeline that writes output.csv. Phase 3 produces the evaluation script, metrics report, and submission package. Every v1 requirement is covered.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (1.1, 2.1): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Data Pipeline & Prompt Engine** - Load all CSVs and images; define tool schema and system/user prompt builders — no API calls yet (completed 2026-06-19)
- [x] **Phase 2: Claim Processor & Output CSV** - Wire pipeline into a working end-to-end run that calls Claude and writes output.csv for all 44 claims (completed 2026-06-21)
- [ ] **Phase 3: Evaluation, Report & Submission Package** - Evaluate on sample_claims.csv, write evaluation_report.md, and finalize the submission package
- [ ] **Phase 4: Gemini Migration** - Switch LLM backend from Anthropic Claude to Google Gemini Flash 2.0
- [ ] **Phase 5: Gemini + Local LLM Setup** - Add a unified LLM provider abstraction (GeminiProvider + OllamaProvider) selectable via LLM_BACKEND env var so the pipeline can run against either Google Gemini Flash 2.0 or a local Ollama model (llama3/mistral) without code changes

## Phase Details

### Phase 1: Data Pipeline & Prompt Engine
**Goal**: All data-loading, image-encoding, risk-flag pre-computation, and prompt-building infrastructure exists and is unit-testable without making any API calls
**Depends on**: Nothing (first phase)
**Requirements**: PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-06, PIPE-07, PIPE-08, PROMPT-01, PROMPT-02, PROMPT-03, PROMPT-04, PROMPT-05, PROMPT-06, PROMPT-07, RISK-01, RISK-02, RISK-03, RISK-04
**Success Criteria** (what must be TRUE):
  1. Running `load_data.py` (or equivalent) loads all three CSVs and returns the correct row counts without errors: 44 claims rows, expected user history rows, 11 evidence rule rows
  2. Given a claim row with semicolon-separated image paths, the image encoder returns a list of base64 content blocks with correct media types and labeled IDs (e.g., "Image 1 — ID: img_1")
  3. Given a claim_object of "car", `get_relevant_rules()` returns only the rules whose `claim_object` is "all" or "car" — not laptop or package rules
  4. `build_system_prompt()` returns a string containing inoculation text against prompt injection and explicit enum definitions for all constrained fields
  5. `build_user_message()` returns a content block list that includes the user history section, the filtered evidence rules, all image blocks, and the task instruction — in the correct order
**Plans**: 5 plans
Plans:
- [ ] 01-PLAN-A.md — Subpackage scaffold + data_loader.py (CSV loaders, rule filter, 14-column constant)
- [ ] 01-PLAN-B.md — image_encoder.py (base64 blocks + [img_N]-labeled multi-image content)
- [ ] 01-PLAN-C.md — risk_flags.py (deterministic history layer + VLM vocabulary + serializer)
- [ ] 01-PLAN-D.md — prompt_builder.py (system prompt, inoculation section, tool schema, user message)
- [ ] 01-PLAN-E.md — pytest suite covering all four modules against real dataset
**UI hint**: no

### Phase 2: Claim Processor & Output CSV
**Goal**: A complete sequential pipeline processes all 44 claims by calling the Claude API and writes a valid output.csv with all 14 required columns after each row
**Depends on**: Phase 1
**Requirements**: PIPE-05, OUT-01, OUT-02, OUT-03, OUT-04, OUT-05, OUT-06, OUT-07, OUT-08
**Success Criteria** (what must be TRUE):
  1. Running `python code/main.py` completes without error and produces an `output.csv` with exactly 44 rows (one per claims.csv row) plus a header
  2. Every row in output.csv has all 14 columns in the correct order; `evidence_standard_met` and `valid_image` are lowercase strings "true" or "false" (not Python booleans)
  3. `risk_flags` and `supporting_image_ids` are semicolon-separated strings; rows with no flags contain the literal string "none" and not an empty string
  4. `claim_status` in every row is exactly one of: supported, contradicted, not_enough_information — no other values appear
  5. output.csv is written incrementally: if the process is killed partway through, already-processed rows are present and readable in the file
**Plans**: 2 plans
Plans:
- [x] 02-01-PLAN.md — code/main.py: helpers (coerce_bool, coerce_enum, normalize_verdict, make_sentinel_row, count_existing_rows) + call_claude (retry/sentinel) + main loop (CLI, auto-resume, CSV+JSONL write)
- [x] 02-02-PLAN.md — test_claim_processor.py: unit tests for all helper functions (bool coercion, enum fallback, sentinel, auto-resume, VLM filtering, history merge)

### Phase 3: Evaluation, Report & Submission Package
**Goal**: An evaluation script computes field-level accuracy against sample_claims.csv ground truth, an evaluation_report.md is written with metrics and operational analysis, and the code/ directory is ready for submission
**Depends on**: Phase 2
**Requirements**: EVAL-01, EVAL-02, EVAL-03, EVAL-04, EVAL-05, EVAL-06, SUB-01, SUB-02, SUB-03, SUB-04
**Success Criteria** (what must be TRUE):
  1. Running `python code/evaluation/main.py` completes without error, prints a field-level accuracy table to stdout, and writes `evaluation/evaluation_report.md`
  2. The evaluation report contains accuracy scores for at least these fields: claim_status, evidence_standard_met, severity, valid_image, risk_flags (set-match), supporting_image_ids (set-match)
  3. risk_flags and supporting_image_ids comparisons are order-independent (set equality, not string equality); free-text fields are excluded from exact-match scoring
  4. The report includes an operational section with: total model calls, total input/output tokens, image count, estimated cost, and measured latency
  5. The report documents at least two prompt strategies or configurations and compares their field-level accuracy results
  6. `code/README.md` exists and contains the exact commands needed to run `main.py` and `evaluation/main.py` from a cold start, including how to set `ANTHROPIC_API_KEY`
**Plans**: TBD

### Phase 4: Gemini Migration: Switch LLM Backend from Anthropic Claude to Google Gemini Flash 2.0
**Goal**: The full 44-claim pipeline runs and writes a valid output.csv using Google Gemini Flash 2.0 as the LLM backend, without any Anthropic API key
**Depends on**: Phase 2
**Requirements**: D-01 through D-11 (see 04-CONTEXT.md)
**Plans**: 3 plans

Plans:
- [ ] 04-01-PLAN.md — ClaimVerdict Pydantic model (prompt_builder.py) + build_gemini_image_parts() (image_encoder.py) + requirements.txt swap (anthropic → google-genai)
- [ ] 04-02-PLAN.md — Migrate code/main.py: call_gemini(), genai.Client init, TRANSIENT_ERRORS, response.parsed, token fields, remove all anthropic references
- [ ] 04-03-PLAN.md — Tests for build_gemini_image_parts() + update README.md to document GOOGLE_API_KEY

### Phase 5: Gemini + Local LLM Setup
**Goal**: A unified LLM provider abstraction sits between main.py and the model backends; setting LLM_BACKEND=gemini (default) calls Gemini Flash 2.0 as before, and setting LLM_BACKEND=ollama routes through the Ollama HTTP API so the full 44-claim pipeline runs locally without any cloud API key
**Depends on**: Phase 4
**Requirements**: PROV-01, PROV-02, PROV-03, PROV-04, PROV-05, PROV-06
**Success Criteria** (what must be TRUE):
  1. `code/pipeline/provider.py` exports a `get_provider(backend: str)` factory that returns either `GeminiProvider` or `OllamaProvider`; both implement the same `generate(claim_row, history_row, relevant_rules) -> tuple` interface (same 5-tuple contract as the current `call_gemini` return)
  2. `GeminiProvider` wraps the existing `call_gemini` logic verbatim — `python code/main.py` with `LLM_BACKEND=gemini` (or unset) produces identical output.csv to Phase 4
  3. `OllamaProvider` calls `POST http://localhost:11434/api/generate` with `model` read from `OLLAMA_MODEL` env var (default `llama3`), sends the same system prompt and user message text (images omitted — Ollama text-only), and parses the JSON response into the same 5-tuple
  4. `code/main.py` reads `LLM_BACKEND` from env at startup and selects the provider via `get_provider()`; `call_gemini` is no longer called directly from `main()`
  5. `pytest code/tests/test_provider.py -x` passes: at minimum, unit tests cover provider factory selection, OllamaProvider request construction (mocked HTTP), and GeminiProvider passthrough
  6. `code/README.md` documents the `LLM_BACKEND`, `OLLAMA_MODEL`, and `OLLAMA_BASE_URL` env vars and gives a one-line Ollama quick-start command (`ollama run llama3`)
**Plans**: 3 plans
Plans:
- [ ] 05-01-PLAN.md — code/pipeline/provider.py: BaseProvider ABC, GeminiProvider (wraps call_gemini), OllamaProvider (httpx POST to Ollama /api/generate, text-only, JSON parse)
- [ ] 05-02-PLAN.md — Wire provider into code/main.py: read LLM_BACKEND env var, call get_provider(), replace direct call_gemini() call with provider.generate(); add OLLAMA_BASE_URL + OLLAMA_MODEL env var reads
- [ ] 05-03-PLAN.md — code/tests/test_provider.py: unit tests for factory, OllamaProvider (mocked httpx), GeminiProvider passthrough; update code/README.md with local LLM setup section
**UI hint**: no

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Data Pipeline & Prompt Engine | 5/5 | Complete   | 2026-06-19 |
| 2. Claim Processor & Output CSV | 2/2 | Complete   | 2026-06-21 |
| 3. Evaluation, Report & Submission Package | 0/TBD | Not started | - |
| 4. Gemini Migration | 0/3 | Not started | - |
| 5. Gemini + Local LLM Setup | 0/3 | Not started | - |
