# Phase 4: Gemini Migration — Switch LLM Backend from Anthropic Claude to Google Gemini Flash 2.0 - Context

**Gathered:** 2026-06-21
**Status:** Ready for planning

<domain>
## Phase Boundary

Replace the Anthropic Claude API client in the existing pipeline (`code/main.py`, `code/pipeline/image_encoder.py`, `code/pipeline/prompt_builder.py`, `code/requirements.txt`) with Google Gemini Flash 2.0 (`gemini-2.0-flash`) so the full 44-claim pipeline runs and produces `output.csv` without an Anthropic API key. Phase 1 pipeline modules (data_loader, risk_flags, prompt_builder system prompt logic) are not redesigned — only the LLM client, content-block format, and structured output mechanism change.

</domain>

<decisions>
## Implementation Decisions

### Gemini SDK & Client Setup
- **D-01:** Use the `google-genai` SDK (`pip install google-genai`). Drop the `anthropic` package from `requirements.txt`. This is the SDK that natively supports Gemini 2.0 Flash and is what Google's official docs recommend.
- **D-02:** Model ID: `gemini-2.0-flash` (stable alias, not pinned to a numbered revision and not the `exp` channel).
- **D-03:** Initialize the client with `client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])` in `main.py` — same explicit-client pattern as the former `anthropic.Anthropic()` initialization. No global `configure()` call.

### Structured Output Strategy
- **D-04:** Enforce the 14-column JSON schema via `response_schema` + JSON mode (not function-calling). Pass a Pydantic model as the `response_schema` in `GenerateContentConfig`.
- **D-05:** Define the Pydantic model (`ClaimVerdict`) in `code/pipeline/prompt_builder.py`, next to the existing `VERDICT_TOOL` dict. This preserves schema ownership in one place. The existing field names, types, and enum constraints carry over unchanged.
- **D-06:** Access the parsed response in `main.py` via `response.parsed` (a validated Pydantic model instance). This replaces `response.content[0].input` from the Anthropic path.

### Image Content Blocks
- **D-07:** Add a new function `build_gemini_image_parts()` to `code/pipeline/image_encoder.py` alongside the existing `build_image_blocks()`. The existing function is kept as-is so Phase 1 tests continue to pass unchanged.
- **D-08:** Each image is encoded as `types.Part.from_bytes(data=<raw_bytes>, mime_type=<mime_type>)` — reuse the base64-decoded bytes already computed by `encode_image()`. No File API uploads, no `file://` URIs.
- **D-09:** Preserve the `[img_N]` label convention: emit a `types.Part.from_text("[img_1]")` block immediately before each image Part, matching the existing label pattern that the system prompt references.

### Backward Compatibility & Env Vars
- **D-10:** Hard cut — remove all `anthropic` SDK imports and `ANTHROPIC_API_KEY` references. `requirements.txt` no longer includes `anthropic`. `README.md` and any `.env.example` updated to document `GOOGLE_API_KEY` only.
- **D-11:** Phase 1 unit tests (81 tests covering data_loader, image_encoder, risk_flags, prompt_builder) are kept as-is — they do not make API calls and remain valid. New tests for `build_gemini_image_parts()` are added (a new test file or appended to the existing image encoder tests).

### Claude's Discretion
- Exact error class names from `google-genai` to use in `TRANSIENT_ERRORS` (equivalent to the former `anthropic.RateLimitError` etc.) — agent should identify the correct `google.api_core.exceptions` or `google.genai.errors` classes.
- Whether to keep `_NeverOverloaded` placeholder pattern or replace it with google-genai's actual exception hierarchy.
- MAX_TOKENS equivalent for Gemini (`max_output_tokens` in `GenerateContentConfig`) — agent should set a reasonable value matching the current `MAX_TOKENS = 1024`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 2 Entry Point (file being migrated)
- `code/main.py` — Full claim processor: client init, retry logic, response parsing, CSV write. This is the primary migration target.

### Phase 1 Pipeline Modules (interfaces that stay the same)
- `code/pipeline/image_encoder.py` — `build_image_blocks()` kept as-is; new `build_gemini_image_parts()` added here.
- `code/pipeline/prompt_builder.py` — `build_system_prompt()`, `build_user_message()`, `VERDICT_TOOL` dict. New `ClaimVerdict` Pydantic model added here.
- `code/pipeline/risk_flags.py` — `VLM_FLAGS`, `HISTORY_FLAGS`, `merge_risk_flags()` — unchanged.
- `code/pipeline/data_loader.py` — `OUTPUT_COLUMNS`, loaders — unchanged.

### Requirements & Decisions
- `.planning/REQUIREMENTS.md` — SUB-02 (secrets from env vars only) applies to `GOOGLE_API_KEY`.
- `.planning/PROJECT.md` — architecture decisions: single LLM call per claim, all images batched, sequential + 1s delay, incremental CSV writes — all preserved.

### Prior Phase Contexts
- `.planning/phases/02-claim-processor-output-csv/02-CONTEXT.md` — D-01 through D-11 define the retry, normalization, logging, and auto-resume patterns to preserve.
- `.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md` — image ID convention (D-03/D-04), tool schema decisions.

### Dependencies
- `code/requirements.txt` — current: `anthropic>=0.28.0,<1.0`. Phase 4 replaces with `google-genai` (latest stable).

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `code/pipeline/image_encoder.py` — `encode_image()` already reads bytes and computes `media_type`; `build_gemini_image_parts()` calls it and wraps the output in `types.Part.from_bytes()`.
- `code/pipeline/prompt_builder.py` — `VERDICT_TOOL` dict defines all 14 fields with types and enums; the new `ClaimVerdict` Pydantic model mirrors this schema.
- `code/main.py` — `coerce_bool()`, `coerce_enum()`, `normalize_verdict()`, `make_sentinel_row()`, `count_existing_rows()` helper functions are all provider-agnostic and remain unchanged.

### Established Patterns
- `TRANSIENT_ERRORS` tuple pattern from `main.py` (lines 65–71) — replicate with google-genai equivalents.
- `response.content[0].input` (Anthropic) → `response.parsed` (Gemini) in `call_claude()` → rename to `call_gemini()`.
- `tool_choice={"type":"tool","name":"submit_claim_verdict"}` (Anthropic) → `response_schema=ClaimVerdict` + `response_mime_type="application/json"` in `GenerateContentConfig`.

### Integration Points
- `call_claude()` in `code/main.py` is the sole API call site — rename and rewrite this function. Everything downstream (normalize_verdict, CSV write, JSONL log) is unchanged.
- `build_user_message()` in `prompt_builder.py` returns a list of content block dicts. For Gemini, the caller (`call_gemini`) converts these to `types.Content` / `types.Part` objects or passes them differently — agent must determine the correct `generate_content` call signature.

</code_context>

<specifics>
## Specific Ideas

- The `call_claude()` function in `main.py` is the clean migration boundary: rename to `call_gemini()`, swap the client, change content-block construction to use `build_gemini_image_parts()`, change response access from `response.content[0].input` to `response.parsed`.
- The system prompt from `build_system_prompt()` is pure text and passes through unchanged — Gemini accepts it as the `system_instruction` parameter in `GenerateContentConfig`.
- `ClaimVerdict` Pydantic model in `prompt_builder.py` should use `Literal[...]` types for enum fields (claim_status, issue_type, severity, object_part) to match the existing tool schema constraints.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 4-gemini-migration-switch-llm-backend-from-anthropic-claude-to*
*Context gathered: 2026-06-21*
