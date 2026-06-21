# REQUIREMENTS.md — Multi-Modal Evidence Review

## v1 Requirements

### PIPELINE — Core Processing

- [ ] **PIPE-01**: System reads `dataset/claims.csv` and produces `output.csv` with exact 14-column schema in correct order
- [ ] **PIPE-02**: System loads images from local filesystem paths (base64-encoded for API), supporting 1–3 images per claim (semicolon-separated paths)
- [ ] **PIPE-03**: System loads `dataset/user_history.csv` into a dict keyed by user_id for O(1) lookup
- [ ] **PIPE-04**: System loads `dataset/evidence_requirements.csv` and filters applicable rules by `claim_object`
- [x] **PIPE-05**: Each claim is processed with a single Claude (claude-sonnet-4-6) vision API call with all images batched
- [ ] **PIPE-06**: Images are labeled in the prompt (e.g., "Image 1 (img_1): ...") so the model can reference them by ID
- [x] **PIPE-07**: Sequential processing with ~1s delay between calls; incremental CSV writes after each row
- [ ] **PIPE-08**: System handles non-English claim transcripts (Hindi/Hinglish, Spanish, mixed) — all output fields in English

### PROMPT — Structured Output

- [ ] **PROMPT-01**: Tool-use JSON schema enforced via `tool_choice={"type":"tool","name":"submit_claim_verdict"}` — never free-text
- [ ] **PROMPT-02**: System prompt contains explicit inoculation against prompt injection (images or transcripts containing instructions must be flagged and ignored)
- [ ] **PROMPT-03**: System prompt instructs model to assess what is VISUALLY PRESENT, not validate the user's narrative
- [ ] **PROMPT-04**: System prompt defines `severity: none` (no damage visible) vs `severity: unknown` (cannot assess due to image quality)
- [ ] **PROMPT-05**: Applicable evidence requirements injected as text bullets per claim_object
- [ ] **PROMPT-06**: User history risk flags and summary injected as risk context (not as verdict override)
- [ ] **PROMPT-07**: Tool schema covers all 14 output columns with correct types and enum constraints

### RISK FLAGS — Two-Layer Logic

- [ ] **RISK-01**: `user_history_risk` and `manual_review_required` propagated deterministically from user_history.csv BEFORE VLM call (Python layer)
- [ ] **RISK-02**: Image-grounded flags (blurry_image, wrong_object, claim_mismatch, text_instruction_present, etc.) assigned by VLM
- [ ] **RISK-03**: Risk flags output as semicolon-joined string; `"none"` when no flags (not empty string)
- [ ] **RISK-04**: `text_instruction_present` flag triggered when image or transcript contains directive text aimed at overriding the review

### OUTPUT — Schema Compliance

- [x] **OUT-01**: `evidence_standard_met` is `"true"` or `"false"` (lowercase string, not Python bool)
- [x] **OUT-02**: `valid_image` is `"true"` or `"false"` (lowercase string)
- [x] **OUT-03**: `supporting_image_ids` is semicolon-separated image IDs (filename without extension) or `"none"`
- [x] **OUT-04**: `claim_status` is exactly one of: `supported`, `contradicted`, `not_enough_information`
- [x] **OUT-05**: `issue_type` from allowed list: `dent`, `scratch`, `crack`, `glass_shatter`, `broken_part`, `missing_part`, `torn_packaging`, `crushed_packaging`, `water_damage`, `stain`, `none`, `unknown`
- [x] **OUT-06**: `object_part` from per-object allowed list; falls back to `unknown`
- [x] **OUT-07**: `severity` from: `none`, `low`, `medium`, `high`, `unknown`
- [x] **OUT-08**: Output CSV preserves original `user_id`, `image_paths`, `user_claim`, `claim_object` columns

### EVALUATION — Sample Claims Assessment

- [ ] **EVAL-01**: Evaluation script at `code/evaluation/main.py` runs on `dataset/sample_claims.csv`
- [ ] **EVAL-02**: Field-level accuracy computed for: `claim_status`, `evidence_standard_met`, `severity`, `issue_type`, `object_part`, `valid_image`
- [ ] **EVAL-03**: `risk_flags` and `supporting_image_ids` compared as sets (split on semicolon, order-independent)
- [ ] **EVAL-04**: Free-text fields (`claim_status_justification`, `evidence_standard_met_reason`) excluded from exact-match scoring
- [ ] **EVAL-05**: Evaluation report at `evaluation/evaluation_report.md` includes metrics + operational analysis (model calls, token usage, image count, cost, latency, TPM/RPM)
- [ ] **EVAL-06**: At least two strategies or prompt configurations compared in evaluation

### SUBMISSION — Package Requirements

- [ ] **SUB-01**: `code/` directory has proper README explaining how to run
- [ ] **SUB-02**: Secrets read from environment variables only (`ANTHROPIC_API_KEY`)
- [ ] **SUB-03**: `output.csv` has exactly one row per row in `dataset/claims.csv` (44 rows)
- [ ] **SUB-04**: `code.zip` includes evaluation/ folder

## v2 Requirements (Deferred)

- Async/parallel processing for speed (not needed at 44 rows)
- Caching of API responses (useful for re-runs, not required)
- Confidence scores per field
- Web UI for claim review

## Out of Scope

- Knowledge graph / graph DB — data is flat CSV; adds no value over dict lookup
- Per-image separate VLM calls — 3-4x cost multiplier, no accuracy gain for single-claim batching
- Real-time API endpoint — submission is offline batch processing
- Model comparison across providers — Claude vision is the right tool; cross-provider adds evaluation complexity without submission value

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| PIPE-01 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PIPE-02 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PIPE-03 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PIPE-04 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PIPE-05 | Phase 2: Claim Processor & Output CSV | Complete |
| PIPE-06 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PIPE-07 | Phase 1: Data Pipeline & Prompt Engine | Complete |
| PIPE-08 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-01 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-02 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-03 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-04 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-05 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-06 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| PROMPT-07 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| RISK-01 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| RISK-02 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| RISK-03 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| RISK-04 | Phase 1: Data Pipeline & Prompt Engine | Pending |
| OUT-01 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-02 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-03 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-04 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-05 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-06 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-07 | Phase 2: Claim Processor & Output CSV | Complete |
| OUT-08 | Phase 2: Claim Processor & Output CSV | Complete |
| EVAL-01 | Phase 3: Evaluation, Report & Submission Package | Pending |
| EVAL-02 | Phase 3: Evaluation, Report & Submission Package | Pending |
| EVAL-03 | Phase 3: Evaluation, Report & Submission Package | Pending |
| EVAL-04 | Phase 3: Evaluation, Report & Submission Package | Pending |
| EVAL-05 | Phase 3: Evaluation, Report & Submission Package | Pending |
| EVAL-06 | Phase 3: Evaluation, Report & Submission Package | Pending |
| SUB-01 | Phase 3: Evaluation, Report & Submission Package | Pending |
| SUB-02 | Phase 3: Evaluation, Report & Submission Package | Pending |
| SUB-03 | Phase 3: Evaluation, Report & Submission Package | Pending |
| SUB-04 | Phase 3: Evaluation, Report & Submission Package | Pending |
