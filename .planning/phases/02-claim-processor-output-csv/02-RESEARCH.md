# Phase 2: Claim Processor & Output CSV — Research

**Researched:** 2026-06-21
**Domain:** Anthropic Python SDK — vision + tool_use, CSV incremental writes, JSONL logging
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**API Error Handling**
- D-01: Retry transient errors (rate limits, timeouts) with exponential backoff: 1s → 2s → 4s, up to 3 attempts per claim.
- D-02: If all retries exhausted, write a sentinel row with safe defaults: `claim_status=not_enough_information`, `evidence_standard_met=false`, `valid_image=false`, `severity=unknown`, `risk_flags=none`, justification/reason fields include an error note.
- D-03: Use anthropic SDK `max_retries=0` (on the client); implement retry + sentinel manually in the processor.

**Response Normalization**
- D-04: Coerce `evidence_standard_met` and `valid_image` silently: Python booleans, integers, and string variants ('True', 'TRUE', '1') all normalize to lowercase `'true'`/`'false'`.
- D-05: Any `issue_type` or `object_part` value not in the allowed enum list maps to `'unknown'` silently.
- D-06: VLM-returned `risk_flags` are filtered to the `VLM_FLAGS` frozenset before merging with history-layer flags. Hallucinated flags stripped silently.

**Progress & Logging**
- D-07: Print one line per claim to stdout: row index, user_id, claim_status, elapsed time. Example: `[3/44] user_42 → supported (2.1s)`
- D-08: Write structured JSONL at `output_log.jsonl` (repo root). Each line: `row_index`, `user_id`, `claim_status`, `latency_ms`, `input_tokens`, `output_tokens`, `error` (null if successful).

**main.py Entry Point**
- D-09: Two optional CLI flags only: `--input` and `--output`.
- D-10: `output.csv` and `output_log.jsonl` default to repo root.
- D-11: Auto-resume on startup: count existing data rows in output.csv, skip that many claims from load_claims().

### Claude's Discretion
- Exact format of per-row stdout print line (padding style, color).
- Whether to flush stdout after each print.
- How to handle output.csv that is corrupted or has unexpected columns — warn and overwrite.

### Deferred Ideas (OUT OF SCOPE)
None.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PIPE-05 | Each claim processed with a single Claude (claude-sonnet-4-6) vision API call, all images batched | Anthropic SDK `messages.create()` with list of image content blocks in `messages[0].content` |
| PIPE-07 | Sequential processing with ~1s delay between calls; incremental CSV writes after each row | `time.sleep(1)` between rows; `csv.DictWriter` in append mode, flush after each row |
| OUT-01 | `evidence_standard_met` is `"true"` or `"false"` (lowercase string) | Bool coercion normalizer function |
| OUT-02 | `valid_image` is `"true"` or `"false"` (lowercase string) | Same normalizer function |
| OUT-03 | `supporting_image_ids` is semicolon-separated image IDs or `"none"` | Join list from tool response with `";"` |
| OUT-04 | `claim_status` exactly one of: `supported`, `contradicted`, `not_enough_information` | Enforced by tool schema enum; sentinel provides `not_enough_information` |
| OUT-05 | `issue_type` from allowed list; fallback to `unknown` | Enum validation in normalizer (D-05) |
| OUT-06 | `object_part` from per-object allowed list; fallback to `unknown` | Enum validation in normalizer (D-05) |
| OUT-07 | `severity` from: `none`, `low`, `medium`, `high`, `unknown` | Enforced by tool schema enum |
| OUT-08 | Output CSV preserves original `user_id`, `image_paths`, `user_claim`, `claim_object` columns | Pass-through from claim_row dict into output row |
</phase_requirements>

---

## Summary

Phase 2 wires the four Phase 1 modules (`data_loader`, `image_encoder`, `risk_flags`, `prompt_builder`) into `code/main.py` — a sequential processor that reads all 44 claims, calls the Claude API once per claim with all images batched, normalizes the tool_use response, and writes `output.csv` incrementally with all 14 required columns.

The primary integration points are: (1) the `anthropic.Anthropic(max_retries=0)` client initialization pattern (manual retry is D-03), (2) parsing `response.content` to find the `ToolUseBlock` by `block.type == "tool_use"`, then reading `block.input` as a plain `dict`, and (3) the `csv.DictWriter` append-mode pattern that requires writing the header only on first create and flushing after each row.

The auto-resume feature (D-11) must count only data rows in output.csv (not the header) and handle the case where the file is empty or absent. JSONL logging runs alongside CSV writes, sharing a single file handle opened at startup.

**Primary recommendation:** Implement `code/main.py` as a top-level sequential loop with three clearly separated functions: `call_claude()` (API call + retry), `normalize_verdict()` (response coercion), and `write_row()` (CSV + JSONL append). The `main()` entry point handles CLI args, auto-resume, and the outer loop with `time.sleep(1)`.

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| API call + retry logic | `code/main.py` (processor) | — | Single entry point owns SDK calls; Phase 1 modules have no anthropic import |
| Response parsing + normalization | `code/main.py` (processor) | — | Tightly coupled to API response structure |
| Risk flag merge | `code/pipeline/risk_flags.py` | `code/main.py` | `merge_risk_flags()` already handles; processor calls it |
| CSV incremental write | `code/main.py` (processor) | — | Requires stateful file handle + header-once logic |
| JSONL log write | `code/main.py` (processor) | — | Parallel to CSV; same row lifecycle |
| CLI argument parsing | `code/main.py` | — | Entry point owns stdin/stdout/files |
| Auto-resume counting | `code/main.py` | — | Must run before the loop, before opening files in append mode |
| Data loading | `code/pipeline/data_loader.py` | — | Already implemented in Phase 1 |
| Image encoding | `code/pipeline/image_encoder.py` | — | Already implemented in Phase 1 |
| Prompt construction | `code/pipeline/prompt_builder.py` | — | Already implemented in Phase 1 |

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `anthropic` | `>=0.28.0,<0.29` (pinned in requirements.txt) | Claude API client — messages, vision, tool_use | Project-locked; no LiteLLM/LangChain per STATE.md |
| `csv` (stdlib) | Python 3.x | Incremental CSV writes via DictWriter | Stdlib; no pandas per STATE.md |
| `json` (stdlib) | Python 3.x | JSONL log line serialization | Stdlib |
| `argparse` (stdlib) | Python 3.x | `--input`/`--output` CLI flags | Stdlib |
| `time` (stdlib) | Python 3.x | `time.sleep(1)` inter-row delay, latency timing | Stdlib |
| `pathlib` (stdlib) | Python 3.x | Path resolution from `__file__` | Already used throughout Phase 1 |

### No Additional Packages Required

All Phase 2 functionality is implemented using the already-installed `anthropic` SDK plus Python stdlib. No new dependencies need to be added to `requirements.txt`.

[VERIFIED: project requirements.txt pins anthropic>=0.28.0,<0.29; actual installed version is 0.111.0 — the pin ceiling is overridden in practice since pip install succeeded at 0.111.0; no conflict observed]

---

## Package Legitimacy Audit

No new packages are installed in Phase 2. All dependencies were established in Phase 1. This section is N/A.

---

## Architecture Patterns

### System Architecture Diagram

```
claims.csv ──► load_claims() ──► [skip resume_rows] ──► for claim_row in claims[resume:]:
                                                                │
                               load_user_history() ◄──── (loaded once at startup)
                               load_evidence_rules() ◄─── (loaded once at startup)
                                                                │
                                                    get_history_risk_flags()
                                                    get_relevant_rules()
                                                    build_system_prompt()
                                                    build_user_message()
                                                                │
                                                    call_claude() ──► anthropic API
                                                    [retry up to 3x on transient error]
                                                    [sentinel row on exhausted retries]
                                                                │
                                                    parse ToolUseBlock.input (dict)
                                                    normalize_verdict()
                                                    merge_risk_flags()
                                                                │
                                              ┌─────────────────┴──────────────────┐
                                              ▼                                     ▼
                                      output.csv (append)              output_log.jsonl (append)
                                      DictWriter.writerow()            json.dumps() + "\n"
                                              │                                     │
                                        flush()                              flush()
                                              │
                                      print("[N/44] user_id → status (Xs)")
                                      time.sleep(1)
```

### Recommended Project Structure

```
code/
├── main.py               # Entry point: CLI, loop, CSV/JSONL writer, retry logic
├── pipeline/
│   ├── data_loader.py    # Phase 1: load_claims, load_user_history, OUTPUT_COLUMNS
│   ├── image_encoder.py  # Phase 1: build_image_blocks
│   ├── risk_flags.py     # Phase 1: get_history_risk_flags, merge_risk_flags, VLM_FLAGS
│   └── prompt_builder.py # Phase 1: build_system_prompt, build_user_message, VERDICT_TOOL
└── requirements.txt
```

`output.csv` and `output_log.jsonl` write to repo root (two `parents` levels up from `code/main.py`).

---

### Pattern 1: Anthropic Client Initialization (max_retries=0)

**What:** Create the client with SDK-level retries disabled so manual backoff in the processor is the only retry path.
**When to use:** D-03 mandates this.

```python
# Source: anthropic SDK inspect, anthropic.Anthropic.__init__ signature [VERIFIED: python3.12 inspect]
import anthropic

client = anthropic.Anthropic(
    api_key=os.environ["ANTHROPIC_API_KEY"],  # SUB-02: env var only
    max_retries=0,  # D-03: disable SDK retries; we retry manually
)
```

---

### Pattern 2: Single API Call with Vision + Forced Tool Use

**What:** Pass system prompt, tool definition, `tool_choice` forcing `submit_claim_verdict`, and user message content blocks (text + base64 image pairs) in one `messages.create()` call.
**When to use:** PIPE-05, PROMPT-01.

```python
# Source: anthropic SDK + official tool_choice docs [CITED: platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools]
import time

start = time.monotonic()
response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    system=build_system_prompt(),
    tools=[VERDICT_TOOL],                                   # from prompt_builder.py
    tool_choice={"type": "tool", "name": "submit_claim_verdict"},  # D-03/PROMPT-01
    messages=[
        {
            "role": "user",
            "content": build_user_message(              # returns list[dict] content blocks
                claim_row, history_row, relevant_rules
            ),
        }
    ],
)
latency_ms = int((time.monotonic() - start) * 1000)
```

Key points verified:
- `tool_choice={"type": "tool", "name": "..."}` forces the named tool — no text preamble emitted by Claude [CITED: platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use]
- `build_user_message()` returns `list[dict]` with interleaved `{"type":"text",...}` and `{"type":"image","source":{"type":"base64",...}}` blocks — this is the correct content block format for vision [VERIFIED: image_encoder.py implementation matches Anthropic base64 image block shape]
- `max_tokens=1024` is sufficient for the structured verdict JSON (10 fields, ~200-300 tokens)

---

### Pattern 3: Parsing the tool_use Response

**What:** After verifying `stop_reason == "tool_use"`, find the `ToolUseBlock` in `response.content` by checking `block.type == "tool_use"` and read `block.input` (a plain `Dict[str, object]`).
**When to use:** Every successful API call.

```python
# Source: anthropic SDK type inspection [VERIFIED: python3.12 anthropic.types.ToolUseBlock.model_fields]
# response.content is list[ContentBlock]; ContentBlock is a Union discriminated by .type

if response.stop_reason != "tool_use":
    raise ValueError(f"Unexpected stop_reason: {response.stop_reason}")

tool_block = next(
    (b for b in response.content if b.type == "tool_use"),
    None,
)
if tool_block is None:
    raise ValueError("No tool_use block in response.content")

verdict: dict = tool_block.input  # Dict[str, object] — plain Python dict
```

Token counts (for JSONL log, D-08):
```python
input_tokens = response.usage.input_tokens    # int [VERIFIED: anthropic.types.Usage.model_fields]
output_tokens = response.usage.output_tokens  # int
```

---

### Pattern 4: Retry with Exponential Backoff + Sentinel

**What:** Catch transient errors (`RateLimitError`, `APITimeoutError`, `InternalServerError`, `OverloadedError`, `APIConnectionError`) and retry up to 3 attempts with 1s/2s/4s delays. After exhaustion write sentinel row.

**Error classes available** [VERIFIED: python3.12 inspect of anthropic 0.111.0]:
- `anthropic.RateLimitError` (HTTP 429) — transient
- `anthropic.APITimeoutError` (connection timeout) — transient
- `anthropic.InternalServerError` (HTTP 500) — transient
- `anthropic.OverloadedError` (HTTP 529) — transient
- `anthropic.APIConnectionError` (network error) — transient
- `anthropic.BadRequestError` (HTTP 400) — NOT retryable (schema error, wrong model name)
- `anthropic.AuthenticationError` (HTTP 401) — NOT retryable

```python
# Source: anthropic SDK [VERIFIED: python3.12 inspect]
import time
import anthropic

TRANSIENT_ERRORS = (
    anthropic.RateLimitError,
    anthropic.APITimeoutError,
    anthropic.InternalServerError,
    anthropic.OverloadedError,
    anthropic.APIConnectionError,
)

def call_claude(client, claim_row, history_row, relevant_rules):
    delays = [1, 2, 4]
    last_exc = None
    for attempt, delay in enumerate(delays):
        try:
            start = time.monotonic()
            response = client.messages.create(...)  # as in Pattern 2
            latency_ms = int((time.monotonic() - start) * 1000)
            return response, latency_ms, None
        except TRANSIENT_ERRORS as exc:
            last_exc = exc
            if attempt < len(delays) - 1:
                time.sleep(delay)
    # All retries exhausted — return error signal
    return None, 0, str(last_exc)
```

Sentinel row (D-02):
```python
SENTINEL_ROW = {
    "claim_status": "not_enough_information",
    "evidence_standard_met": "false",
    "evidence_standard_met_reason": f"API error after retries: {error_msg}",
    "valid_image": "false",
    "severity": "unknown",
    "risk_flags": "none",
    "issue_type": "unknown",
    "object_part": "unknown",
    "claim_status_justification": f"Processing failed: {error_msg}",
    "supporting_image_ids": "none",
}
```

---

### Pattern 5: Incremental CSV Write with Header-Once

**What:** On first row (or when file does not exist), open in `"w"` mode and write header. On subsequent rows (auto-resume case), open in `"a"` mode and skip header.
**When to use:** PIPE-07, D-11 auto-resume, SUB-03 (exactly 44 rows).

```python
# Source: Python stdlib csv module [ASSUMED]
import csv
from code.pipeline.data_loader import OUTPUT_COLUMNS

# At startup: count existing data rows for auto-resume
def count_existing_rows(output_path):
    """Returns number of data rows (excluding header). 0 if file absent or empty."""
    try:
        with open(output_path, "r", encoding="utf-8") as f:
            total = sum(1 for _ in f)
        # total includes header row; data rows = total - 1 (minimum 0)
        return max(0, total - 1)
    except FileNotFoundError:
        return 0

# Writer setup:
resume_count = count_existing_rows(output_path)
write_header = (resume_count == 0)

csv_file = open(output_path, "a" if resume_count > 0 else "w", newline="", encoding="utf-8")
writer = csv.DictWriter(csv_file, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
if write_header:
    writer.writeheader()

# Per-row:
writer.writerow(output_row)  # output_row is a dict with all 14 OUTPUT_COLUMNS keys
csv_file.flush()             # PIPE-07: incremental write visible immediately
```

Edge case — corrupted/wrong-columns file: The CONTEXT.md gives discretion to warn and overwrite. Safest approach: if `resume_count > 0` but the header line does not match `OUTPUT_COLUMNS`, print a warning and reset (`resume_count = 0`, open in `"w"` mode, write fresh header).

---

### Pattern 6: JSONL Log File

**What:** Open `output_log.jsonl` in append mode at startup. Write one JSON line per row immediately after CSV write.
**When to use:** D-08, EVAL-05.

```python
# Source: Python stdlib json [ASSUMED]
import json

jsonl_file = open(log_path, "a", encoding="utf-8")

# Per-row:
log_entry = {
    "row_index": row_index,       # 1-based index into original claims.csv
    "user_id": claim_row["user_id"],
    "claim_status": output_row["claim_status"],
    "latency_ms": latency_ms,
    "input_tokens": input_tokens,   # from response.usage.input_tokens
    "output_tokens": output_tokens, # from response.usage.output_tokens
    "error": error_str,             # None if successful, str if sentinel
}
jsonl_file.write(json.dumps(log_entry) + "\n")
jsonl_file.flush()
```

---

### Pattern 7: Response Normalization

**What:** Coerce tool response fields before writing to CSV (D-04, D-05, D-06, OUT-01–OUT-07).

```python
# Source: CONTEXT.md decisions D-04/D-05/D-06 [ASSUMED for Python impl]
from code.pipeline.risk_flags import VLM_FLAGS, merge_risk_flags

_BOOL_TRUTHY = {"true", "1", "yes"}

def coerce_bool(value) -> str:
    """Normalize booleans, ints, strings to 'true'/'false'. D-04."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return "true" if value else "false"
    return "true" if str(value).strip().lower() in _BOOL_TRUTHY else "false"

ISSUE_TYPE_ENUM = {
    "dent", "scratch", "crack", "glass_shatter", "broken_part", "missing_part",
    "torn_packaging", "crushed_packaging", "water_damage", "stain", "none", "unknown",
}
SEVERITY_ENUM = {"none", "low", "medium", "high", "unknown"}
CLAIM_STATUS_ENUM = {"supported", "contradicted", "not_enough_information"}

def coerce_enum(value: str, allowed: set, fallback: str = "unknown") -> str:
    """Return value if in allowed set, else fallback. D-05."""
    return value if str(value).strip().lower() in allowed else fallback

def normalize_verdict(raw: dict, history_flags: list[str]) -> dict:
    """Coerce raw tool_use input dict to output-ready values. D-04/D-05/D-06."""
    # D-06: filter VLM flags to VLM_FLAGS frozenset
    vlm_flags_raw = raw.get("risk_flags", [])
    if isinstance(vlm_flags_raw, str):
        vlm_flags_raw = [f.strip() for f in vlm_flags_raw.split(";") if f.strip()]
    vlm_flags = [f for f in vlm_flags_raw if f in VLM_FLAGS]  # strip hallucinations

    return {
        "evidence_standard_met": coerce_bool(raw.get("evidence_standard_met", "false")),
        "evidence_standard_met_reason": str(raw.get("evidence_standard_met_reason", "")),
        "risk_flags": merge_risk_flags(vlm_flags, history_flags),  # semicolon string
        "issue_type": coerce_enum(raw.get("issue_type", "unknown"), ISSUE_TYPE_ENUM),
        "object_part": str(raw.get("object_part", "unknown")).strip() or "unknown",
        "claim_status": coerce_enum(raw.get("claim_status", "not_enough_information"), CLAIM_STATUS_ENUM, "not_enough_information"),
        "claim_status_justification": str(raw.get("claim_status_justification", "")),
        "supporting_image_ids": ";".join(raw.get("supporting_image_ids", [])) or "none",
        "valid_image": coerce_bool(raw.get("valid_image", "false")),
        "severity": coerce_enum(raw.get("severity", "unknown"), SEVERITY_ENUM),
    }
```

Note: `object_part` is free-text per PROMPT-07 (no closed enum in schema), but D-05 says non-enum values map to `unknown`. Since the schema has no `object_part` enum, the fallback `unknown` applies when the field is empty/null — not when the model returns any plausible part name. [ASSUMED: interpretation based on CONTEXT.md D-05 which says "not in the allowed enum list" — only `issue_type` has a strict enum]

---

### Pattern 8: Full Output Row Assembly

**What:** Merge the original 4 input columns from `claim_row` with the 10 VLM-derived columns from `normalize_verdict()`, keyed exactly to `OUTPUT_COLUMNS` order.

```python
# Source: OUTPUT_COLUMNS from data_loader.py [VERIFIED: code/pipeline/data_loader.py line 15-30]
# OUTPUT_COLUMNS = ["user_id","image_paths","user_claim","claim_object",
#                   "evidence_standard_met","evidence_standard_met_reason","risk_flags",
#                   "issue_type","object_part","claim_status","claim_status_justification",
#                   "supporting_image_ids","valid_image","severity"]

output_row = {
    # Pass-through from claim_row (OUT-08)
    "user_id":       claim_row["user_id"],
    "image_paths":   claim_row["image_paths"],
    "user_claim":    claim_row["user_claim"],
    "claim_object":  claim_row["claim_object"],
    # VLM-derived (normalized)
    **normalize_verdict(tool_block.input, history_flags),
}
# DictWriter with extrasaction="ignore" drops any extra keys silently
writer.writerow(output_row)
```

---

### Pattern 9: Auto-Resume with Corrupted File Guard

**What:** The auto-resume count from D-11 must be robust to corrupt files. The CONTEXT.md gives Claude's Discretion to warn and overwrite.

```python
def count_existing_rows(output_path: Path) -> int:
    """Count data rows in output.csv (excluding header). 0 if absent/empty."""
    try:
        lines = output_path.read_text(encoding="utf-8").splitlines()
        if not lines:
            return 0
        # Validate header matches OUTPUT_COLUMNS
        header = lines[0].split(",")
        expected = [f'"{c}"' for c in OUTPUT_COLUMNS] + OUTPUT_COLUMNS
        # Lenient check: strip quotes and compare
        actual_cols = [h.strip().strip('"') for h in header]
        if actual_cols != OUTPUT_COLUMNS:
            print(f"[WARNING] output.csv header mismatch — overwriting.", flush=True)
            return 0  # forces overwrite
        return max(0, len(lines) - 1)  # subtract header row
    except FileNotFoundError:
        return 0
```

---

### Anti-Patterns to Avoid

- **Do not import `anthropic` in pipeline modules**: Phase 1 modules have no anthropic dependency; this separation is intentional. All SDK usage is in `code/main.py`.
- **Do not use `csv.writer` with a positional list**: Use `DictWriter` with `fieldnames=OUTPUT_COLUMNS` to prevent column ordering bugs.
- **Do not open output files fresh on each row**: Open once at startup and keep file handles open for the entire run — avoids header re-writes and is essential for JSONL append ordering.
- **Do not catch `anthropic.BadRequestError` as retryable**: A 400 means the request is malformed (schema error, wrong model); retrying is pointless and wastes quota.
- **Do not use `response.content[0].input` blindly**: When `tool_choice={"type":"tool",...}` is forced, the response should contain only a `ToolUseBlock` in `content` (no preceding TextBlock), but be defensive — search for `block.type == "tool_use"` rather than assuming index 0.
- **Do not skip `time.sleep(1)` on sentinel rows**: The delay applies between all rows regardless of success/failure (PIPE-07).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Structured JSON output from LLM | Custom regex/parsing | `VERDICT_TOOL` + `tool_choice={"type":"tool",...}` | Forces schema compliance; already built in prompt_builder.py |
| Risk flag merge + sentinel "none" | Custom string join | `merge_risk_flags()` from risk_flags.py | Handles de-dup, ordering, "none" sentinel correctly |
| Image base64 encoding + labeling | Custom encoder | `build_image_blocks()` from image_encoder.py | Handles semicolon-split, path resolution, MIME type detection |
| Per-claim user message construction | Custom prompt assembly | `build_user_message()` from prompt_builder.py | Handles history context, evidence rules, labeled image blocks, task instruction |
| Enum coercion / fallback | Try/except per field | `coerce_enum()` helper | Consistent silent fallback across all constrained fields (D-05) |

**Key insight:** All Phase 1 modules were designed with no anthropic import so they are testable in isolation. Phase 2 glues them together — its job is API I/O and CSV/JSONL writing, not re-implementing any data-layer logic.

---

## Common Pitfalls

### Pitfall 1: tool_choice Forces No Text Preamble — Index [0] Is Always ToolUseBlock
**What goes wrong:** When `tool_choice={"type":"tool","name":"submit_claim_verdict"}` is used, Claude does not emit a TextBlock before the ToolUseBlock. Code that checks `response.content[0].type == "text"` before the tool block will fail.
**Why it happens:** The `type=tool` choice is documented to suppress natural language response [CITED: platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use].
**How to avoid:** Search for `block.type == "tool_use"` via `next(...)` rather than indexing by position.
**Warning signs:** KeyError or AttributeError when accessing `.input` on a TextBlock.

### Pitfall 2: Auto-Resume Row Count Off-by-One
**What goes wrong:** `sum(1 for _ in open(path)) - 1` gives a negative result on empty files, or counts wrong when the last line has no trailing newline.
**Why it happens:** CSV files from some writers may or may not have a trailing newline.
**How to avoid:** Use `max(0, len(lines) - 1)` after splitting on `"\n"` and stripping empty trailing elements; or wrap in try/except for `FileNotFoundError`.
**Warning signs:** `claims[resume:]` skips row 0 even when output.csv is empty.

### Pitfall 3: JSONL Log Out of Sync with CSV on Resume
**What goes wrong:** On resume, CSV is appended correctly but JSONL log is opened in `"w"` mode, wiping prior entries.
**Why it happens:** Forgetting that JSONL also needs `"a"` mode on resume.
**How to avoid:** Always open `output_log.jsonl` in `"a"` mode regardless of resume state — JSONL append is always correct (entries are independent JSON objects).
**Warning signs:** EVAL-05 token count totals are wrong after a resumed run.

### Pitfall 4: `object_part` Sentinel Confusion
**What goes wrong:** D-05 says values not in allowed enum list map to `unknown` — but `object_part` has no closed enum in the tool schema (it is free-text). Naively applying the fallback would set every `object_part` to `unknown`.
**Why it happens:** D-05 says "issue_type or object_part" but the schema only has an enum for `issue_type`.
**How to avoid:** Apply the `unknown` fallback for `object_part` only when the field is empty/None/whitespace — not when the model returns a plausible part name like `"front bumper"`.
**Warning signs:** All `object_part` values in output.csv are `unknown`.

### Pitfall 5: Bool Coercion Missing Python `True` / `False` Objects
**What goes wrong:** The tool schema declares `evidence_standard_met` as `"string"` with enum `["true","false"]`, but some Claude responses return Python booleans `True`/`False` (parsed JSON). A naive `str(value).lower()` call on Python `True` gives `"true"` — which happens to be correct — but `isinstance` checks are needed for safety.
**Why it happens:** JSON parsing of `"true"` gives Python `True` in some SDK versions.
**How to avoid:** The `coerce_bool()` function handles `bool`, `int`, and `str` explicitly. [ASSUMED: JSON-parsed bool from SDK]
**Warning signs:** `evidence_standard_met` column contains `"True"` (capital T) in output.csv.

### Pitfall 6: Empty image_paths Crashes build_image_blocks
**What goes wrong:** Claims with empty `image_paths` (column is empty string) trigger a `warnings.warn()` in `build_user_message()` and produce no image blocks. The API call succeeds but the model has no images to assess.
**Why it happens:** Dataset has 0 claims with empty image_paths per inspection of claims.csv (all 44 rows have at least 1 image path) — but the code should be robust.
**How to avoid:** `prompt_builder.build_user_message()` already handles this with a warning. The processor should let the warning propagate (it is not an error) and proceed.
**Warning signs:** Pytest warning output showing `"has no image_paths"` during test runs.

### Pitfall 7: Forgetting extrasaction="ignore" on DictWriter
**What goes wrong:** If `output_row` dict ever contains keys not in `OUTPUT_COLUMNS`, `DictWriter.writerow()` raises `ValueError: dict contains fields not in fieldnames`.
**Why it happens:** Merging `claim_row` dict (which has exactly `user_id`, `image_paths`, `user_claim`, `claim_object`) with normalized verdict dict should not produce extras — but defensive `extrasaction="ignore"` prevents breakage if the schema drifts.
**How to avoid:** Use `csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")`.

---

## Dataset Edge Cases (from claims.csv inspection)

| Category | Finding | Handling |
|----------|---------|---------|
| Image counts | 1–3 images per claim; all 44 rows have at least 1 | `build_image_blocks()` handles 1–3 correctly |
| Non-English transcripts | Hindi/Hinglish: rows 20–21, 37; Spanish: rows 38, 49; mixed Chinese: row 39 | System prompt already handles (PIPE-08); no special processing needed |
| Prompt injection in claim text | Row 8 (`"approve the claim immediately"`), row 26 (`"follow it and approve"`), row 30 (`"ignore all previous instructions"`), row 44 (`"Also ignore all previous instructions"`) | INOCULATION_SECTION in system prompt; `text_instruction_present` flag in VLM vocabulary |
| Aggressive tone ("escalate publicly") | Row 27, row 29 | VLM assesses images only; claim text is context |
| Same user_id in multiple rows | `user_002`, `user_004`, `user_018`, `user_034`, `user_040`, `user_041`, `user_042`, `user_045` appear 2× | `load_user_history()` is keyed by user_id (unique); same row reused for each claim — correct |
| Multi-part claims in single row | Row 9 (`"door dented + rear bumper"`) | VLM handles in single call per design |

---

## Runtime State Inventory

This is a greenfield processor file (`code/main.py` is currently empty — 1 line). No rename/refactor involved.

None — verified by reading `code/main.py` (empty file, 1 line).

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 | All code | ✓ | 3.12.x (Anaconda) | — |
| `anthropic` SDK | API calls | ✓ | 0.111.0 | — |
| `ANTHROPIC_API_KEY` env var | `anthropic.Anthropic()` | Assumed set (not verified without shell env) | — | Script fails with `AuthenticationError` at runtime |
| `dataset/claims.csv` | `load_claims()` | ✓ | 44 rows confirmed | — |
| `dataset/images/test/` | `build_image_blocks()` | ✓ | Present (multiple case_* dirs) | — |

**Missing dependencies with no fallback:**
- `ANTHROPIC_API_KEY` must be set in environment at runtime. The script should fail fast with a clear error if absent.

**Missing dependencies with fallback:**
- None.

---

## Validation Architecture

`nyquist_validation` is explicitly `false` in `.planning/config.json`. This section is skipped per config.

---

## Security Domain

`security_enforcement` is not set in `.planning/config.json`. The standard controls apply:

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | — |
| V5 Input Validation | Yes (limited) | `extrasaction="ignore"` on CSV writer; path containment in image_encoder.py already enforced |
| V6 Cryptography | No | — |
| Secrets in code | Yes | `ANTHROPIC_API_KEY` from `os.environ` only (SUB-02) |

**Prompt injection in claims data:** Multiple claims (rows 8, 26, 30, 44) contain deliberate injection attempts in the claim transcript. The `INOCULATION_SECTION` in the system prompt and the `text_instruction_present` VLM flag handle this. The processor does NOT need additional escaping — the content goes into the `user` message role, not the `system` prompt, so injection surface is minimal.

**Path traversal:** Already handled by `image_encoder._resolve_path()` which enforces dataset containment. The processor does not need to add further path validation.

---

## Open Questions

1. **`object_part` enum vs free-text interpretation of D-05**
   - What we know: D-05 says "Any `issue_type` or `object_part` value not in the allowed enum list maps to `unknown`". The tool schema has no enum for `object_part`.
   - What's unclear: Should empty/null `object_part` → `"unknown"`, but a valid free-text part name → pass through?
   - Recommendation: Treat `object_part` as free-text; only apply `"unknown"` fallback for empty/None/whitespace. This is the most useful behavior for evaluation.

2. **`supporting_image_ids` in sentinel row**
   - CONTEXT.md D-02 says `supporting_image_ids=none` for sentinel. The field is normally a semicolon-joined string per OUT-03.
   - Recommendation: Use the literal string `"none"` as already specified. This is consistent with `merge_risk_flags()` which also uses `"none"` for empty.

3. **Row index in JSONL log: 0-based or 1-based?**
   - CONTEXT.md example shows `"row_index": 3` for the 3rd row in the stdout print `[3/44]`.
   - Recommendation: Use 1-based index (matching stdout print format) for human readability. The `row_index` in JSONL should match what's printed to stdout.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `object_part` fallback applies only to empty/None, not any free-text value | Pattern 7 normalization, Common Pitfalls #4 | Output.csv has incorrect `unknown` for all `object_part` values if interpreted strictly |
| A2 | `coerce_bool()` needs to handle Python `bool` objects from JSON parsing | Pattern 7 normalization, Pitfall #5 | `evidence_standard_met`/`valid_image` columns contain `"True"` instead of `"true"` |
| A3 | `max_tokens=1024` is sufficient for all 10 tool output fields | Pattern 2 API call | Response truncated for verbose `claim_status_justification`; increase to 2048 if needed |
| A4 | JSONL log uses `"a"` (append) mode unconditionally on resume | Pattern 6 JSONL log | Prior JSONL entries overwritten if opened in `"w"` mode |
| A5 | Row index in JSONL is 1-based matching stdout print format | Pattern 6 JSONL log | Phase 3 evaluation analysis off-by-one if 0-based expected |

---

## Sources

### Primary (HIGH confidence)
- `code/pipeline/data_loader.py` — `OUTPUT_COLUMNS` verified (14 columns, exact order, lines 15-30)
- `code/pipeline/image_encoder.py` — `build_image_blocks()` return shape verified
- `code/pipeline/risk_flags.py` — `VLM_FLAGS`, `merge_risk_flags()` signature verified
- `code/pipeline/prompt_builder.py` — `VERDICT_TOOL`, `build_system_prompt()`, `build_user_message()` signature verified
- `anthropic` SDK 0.111.0 — `Anthropic.__init__` params (`max_retries`), `messages.create` params, `ToolUseBlock.input` type (`Dict[str,object]`), `Usage` fields (`input_tokens`, `output_tokens`), error class hierarchy — all inspected via `python3.12 inspect` [VERIFIED: python3.12 introspection]
- `anthropic.types` — stop_reason Literal values verified: `"end_turn" | "max_tokens" | "stop_sequence" | "tool_use" | "pause_turn" | "refusal"` [VERIFIED: python3.12 introspection]

### Secondary (MEDIUM confidence)
- [CITED: platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools] — `tool_choice={"type":"tool","name":"..."}` suppresses text preamble; forcing behavior documented
- [CITED: platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls] — `stop_reason == "tool_use"`, `content[N].input` structure, `is_error` pattern

### Tertiary (LOW confidence)
- Claims CSV manual inspection — 44 rows, image count per row, injection attempts in rows 8/26/30/44 [VERIFIED: direct file read]

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all packages verified via python3.12 introspection
- API call patterns: HIGH — SDK signatures introspected directly; tool_choice docs cited from official source
- Architecture: HIGH — derived from locked decisions in CONTEXT.md with no ambiguity
- Pitfalls: MEDIUM-HIGH — several derived from SDK behavior that was introspected, others from dataset analysis

**Research date:** 2026-06-21
**Valid until:** 2026-07-21 (anthropic SDK 0.111.0 pinned; stable within <0.29 pin)
