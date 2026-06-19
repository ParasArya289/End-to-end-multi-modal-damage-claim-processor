# Phase 1: Data Pipeline & Prompt Engine - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-19
**Phase:** 1-data-pipeline-prompt-engine
**Areas discussed:** Module structure, Image ID convention, Test approach, Prompt injection defense depth

---

## Module Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Single module per concern | data_loader.py, image_encoder.py, prompt_builder.py, risk_flags.py | ✓ |
| All in one pipeline.py | Everything in a single file with clearly separated sections | |
| Package layout (code/src/) | Proper Python package under code/src/ with __init__.py | |

**Follow-up — file location:**

| Option | Description | Selected |
|--------|-------------|----------|
| code/ flat | Modules alongside code/main.py | |
| code/pipeline/ subpackage | Modules in code/pipeline/ with __init__.py | ✓ |

**User's choice:** One module per concern, organized as a `code/pipeline/` subpackage.
**Notes:** Clean separation so Phase 2 can import individual modules; subpackage adds clarity over flat layout.

---

## Image ID Convention

| Option | Description | Selected |
|--------|-------------|----------|
| Sequential labels (img_1, img_2, img_3) | Position-based IDs | |
| Filename stem (e.g. img_1) | Strip extension from filename | ✓ |

**Discovery:** Both approaches converge — the actual image filenames are `img_1.jpg`, `img_2.jpg`, `img_3.jpg`, and the ground-truth `supporting_image_ids` in `sample_claims.csv` uses `img_1`, `img_2`, `img_3`. Confirmed as filename stems.

**User's choice:** Filename stem, confirmed as `img_1` / `img_2` / `img_3`.
**Notes:** Must match ground truth exactly for evaluation accuracy.

---

## Test Approach

| Option | Description | Selected |
|--------|-------------|----------|
| pytest with small fixtures | Fixture CSVs, tests in code/tests/ | |
| Inline __main__ smoke test | Print-based, no automation | |
| No formal tests | Skip tests entirely | |

**Follow-up — test location:**

| Option | Description | Selected |
|--------|-------------|----------|
| code/tests/ | Top-level tests directory | |
| code/pipeline/tests/ | Tests inside the subpackage | ✓ |

**Follow-up — data source:**

| Option | Description | Selected |
|--------|-------------|----------|
| Small purpose-built fixtures | 2-3 row mini-CSVs | |
| Real dataset files | Import from dataset/ | ✓ |
| Both | Fixtures + integration smoke test | |

**User's choice:** pytest, tests in `code/pipeline/tests/`, using real dataset files.
**Notes:** No API calls in any Phase 1 test.

---

## Prompt Injection Defense Depth

| Option | Description | Selected |
|--------|-------------|----------|
| Structured if-detected-do-X rule | Named flag + explicit action | ✓ |
| Single inoculation sentence | Brief line about ignoring embedded instructions | |
| You decide | Claude picks appropriate depth | |

**Follow-up — coverage scope:**

| Option | Description | Selected |
|--------|-------------|----------|
| Cover both images and transcript | Guard both vectors | ✓ |
| Images only | Lower risk on transcripts | |

**User's choice:** Structured rule covering both images and transcripts: if detected, set `text_instruction_present` in risk_flags and assess on visual evidence only.
**Notes:** Rule is a distinct section in `build_system_prompt()` so it can be tested and updated independently.

---

## Claude's Discretion

- Exact wording of non-inoculation system prompt sections (role framing, visually-assess instruction)
- Severity definition phrasing within the system prompt
- Order of content within individual sections (only the high-level order across sections is locked)

## Deferred Ideas

None — discussion stayed within phase scope.
