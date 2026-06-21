# Phase 2: Claim Processor & Output CSV - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-21
**Phase:** 02-claim-processor-output-csv
**Areas discussed:** API error handling, Response normalization, Progress & logging, main.py entry point

---

## API Error Handling

| Option | Description | Selected |
|--------|-------------|----------|
| Retry with backoff | Retry up to 3 times with exponential backoff, then write sentinel row | ✓ |
| Abort immediately | Raise exception and stop on first error | |
| Skip and continue | Log error, skip row entirely (output.csv < 44 rows) | |

**User's choice:** Retry with backoff

---

| Option | Description | Selected |
|--------|-------------|----------|
| Safe defaults | claim_status=not_enough_information, evidence_standard_met=false, etc. | ✓ |
| Empty strings | Write empty strings for all generated fields | |
| Error marker | Write claim_status=error (violates OUT-04) | |

**User's choice:** Safe defaults for sentinel row after exhausted retries

---

| Option | Description | Selected |
|--------|-------------|----------|
| Exponential backoff | 1s → 2s → 4s between retries (3 attempts) | ✓ |
| Fixed 5s delay | 5s between all retries regardless of error type | |
| anthropic SDK built-in | Use max_retries parameter — less control over per-row logging | |

**User's choice:** Exponential backoff (1s → 2s → 4s)

---

## Response Normalization

| Option | Description | Selected |
|--------|-------------|----------|
| Coerce silently | Convert True/False/1 etc. to 'true'/'false' without logging | ✓ |
| Strict reject | Treat non-string values as error, fall back to sentinel | |
| Log and coerce | Same as coerce but emit WARNING log line | |

**User's choice:** Coerce silently (evidence_standard_met / valid_image)

---

| Option | Description | Selected |
|--------|-------------|----------|
| Map to 'unknown' | Out-of-enum issue_type/object_part maps to 'unknown' silently | ✓ |
| Keep as-is | Write raw model value (may produce invalid rows) | |
| Log and map to 'unknown' | Map to 'unknown' + log at WARNING level | |

**User's choice:** Map to 'unknown' silently

---

| Option | Description | Selected |
|--------|-------------|----------|
| Filter to VLM_FLAGS vocabulary | Strip flags not in frozenset, merge with history flags | ✓ |
| Accept any string flag | Trust raw model flag list without filtering | |
| Filter + log unknowns | Filter and log stripped flags at DEBUG level | |

**User's choice:** Filter to VLM_FLAGS vocabulary (silently)

---

## Progress & Logging

| Option | Description | Selected |
|--------|-------------|----------|
| Per-row print | One line per claim: index, user_id, claim_status, elapsed time | ✓ |
| Progress bar (tqdm) | Live progress bar with ETA (adds dependency) | |
| Silent (summary only) | No per-row output, summary at end only | |

**User's choice:** Per-row print to stdout

---

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — JSONL log file | Write output_log.jsonl with row_index, tokens, latency, error per claim | ✓ |
| No — stdout only | Per-row prints to stdout only, no persistent log | |
| Optional via flag | Off by default, enabled with --log flag | |

**User's choice:** Always write JSONL log file (feeds Phase 3 EVAL-05)

---

## main.py Entry Point

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal flags | --input and --output only, clean defaults | ✓ |
| Plain script — no flags | Hardcoded paths, zero CLI complexity | |
| Rich CLI (argparse) | Full flag set (--log, --dry-run, --resume, --delay) | |

**User's choice:** Minimal flags (--input, --output)

---

| Option | Description | Selected |
|--------|-------------|----------|
| Repo root | output.csv at repo root (same as AGENTS.md) | ✓ |
| code/ directory | output.csv in code/output.csv | |
| CWD at runtime | Wherever python is called from | |

**User's choice:** Repo root for output.csv and output_log.jsonl

---

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — auto-resume | Count existing rows in output.csv, skip that many on startup | ✓ |
| No resume support | Always overwrite output.csv from row 0 | |
| Resume via --resume flag | Only resume when flag is explicitly passed | |

**User's choice:** Auto-resume (zero-flag, re-run same command to continue)

---

## Claude's Discretion

- Exact format of per-row stdout print line (padding, color, truncation)
- Whether to flush stdout after each print or rely on buffering
- Handling of corrupted/unexpected output.csv on startup (warn and overwrite vs abort)

## Deferred Ideas

None — discussion stayed within phase scope.
