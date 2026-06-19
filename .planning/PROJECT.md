# PROJECT.md — Multi-Modal Evidence Review (HackerRank Orchestrate)

## What This Is

A claim-verification system that decides whether submitted images **support**, **contradict**, or provide **not enough information** for damage claims across three object types: cars, laptops, and packages.

The system reads `dataset/claims.csv`, inspects images using a Vision LLM, cross-checks user history, and applies evidence-standard rules — then produces `output.csv` with structured verdicts.

## Core Value

**Accurate, image-grounded verdicts on damage claims** — the primary trust signal for a claims manager deciding whether to approve, reject, or escalate a claim.

## Architecture Philosophy

> Simplicity over complexity. Fast, clean mental model. No over-engineering.

- Single pipeline: CSV row → load images + history + evidence rules → VLM prompt → structured JSON → output row
- No graph DB, no embeddings, no microservices
- User history scoring: simple lookup + rule-based risk flag propagation (not a full knowledge graph — the data is a flat CSV)
- One model call per claim (batch images in a single multimodal prompt)
- Evaluation is a separate script that runs on `sample_claims.csv` and computes field-level accuracy

## User's Architecture Note

> "Pick simplicity over complexity — fast system with clean mental model."
> "First source of truth is images, then claim history, then other things."
> "Knowledge graph for customer history was suggested, but we agreed a scored lookup from user_history.csv is sufficient since the data is already flat."

## Domain Context

This mirrors real-world insurance/warranty claim fraud detection:
- Customers can submit wrong images, different cars, screenshots, or manipulated photos
- High-frequency claimants with rejection history are elevated risk
- Images are the ground truth — history adds risk context but cannot override clear visual evidence
- Claims managers look for: wrong object, wrong part, exaggerated severity, implausible damage narrative

## Inputs

| File | Role |
|------|------|
| `dataset/claims.csv` | 44 test rows to process |
| `dataset/sample_claims.csv` | 20 labeled rows for evaluation |
| `dataset/user_history.csv` | Risk context per user |
| `dataset/evidence_requirements.csv` | Minimum image evidence rules |
| `dataset/images/test/` | Test images |
| `dataset/images/sample/` | Sample images |

## Outputs

- `output.csv` — predictions for all 44 claims rows
- `evaluation/evaluation_report.md` — metrics + operational analysis

## Key Technical Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Use Claude claude-sonnet-4-6 with vision | Best multimodal accuracy, supports multiple images per call | Selected |
| Single LLM call per claim (all images batched) | Minimizes cost and latency vs per-image calls | Selected |
| Structured JSON output with Pydantic | Reliable field extraction, no post-processing regex hacks | Selected |
| Flat user history lookup (not graph) | Data is already a CSV; graph adds no value here | Selected |
| Python with anthropic SDK | Fast to write, reproducible, evaluator-friendly | Selected |
| Evaluation as separate script | Clean separation, runs independently on sample data | Selected |

## Requirements

### Active
- [ ] Read claims.csv and produce output.csv with exact schema
- [ ] Inspect images via VLM for each claim
- [ ] Apply evidence_requirements.csv rules per claim_object and issue family
- [ ] Cross-reference user_history.csv for risk flags
- [ ] Produce all 14 required output columns in correct order
- [ ] Include evaluation/ folder with sample_claims.csv metrics
- [ ] Include evaluation_report.md with operational analysis
- [ ] Handle multi-image claims (semicolon-separated paths)
- [ ] Handle non-English claim transcripts (e.g., Hindi/Hinglish)
- [ ] Detect risk flags: blurry, wrong_object, claim_mismatch, text_instruction_present, etc.
- [ ] Estimate severity: none/low/medium/high/unknown

### Out of Scope
- Real-time API / web service — not needed for submission
- Knowledge graph infrastructure — overkill for flat CSV data
- Per-image separate LLM calls — would multiply cost 3-4x unnecessarily

## Evolution

This document evolves at phase transitions.

---
*Initialized: 2026-06-19*

## Phase 1 Complete — 2026-06-19

Phase 1 (Data Pipeline & Prompt Engine) delivered:
- `code/pipeline/data_loader.py` — CSV loaders for claims (44 rows), user history (47 users), evidence rules (11 rules)
- `code/pipeline/image_encoder.py` — base64 image encoding with `[img_N]` labeled content blocks
- `code/pipeline/risk_flags.py` — two-layer risk flag system (deterministic history layer + VLM vocabulary)
- `code/pipeline/prompt_builder.py` — system prompt with inoculation, VERDICT_TOOL schema, per-claim user message builder
- `code/pipeline/tests/` — 81-test suite covering all four modules, 18/18 requirements verified

Next: Phase 2 — Claim Processor & Output CSV

*Last updated: 2026-06-19*
