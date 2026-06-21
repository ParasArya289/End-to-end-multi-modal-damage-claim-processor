# Phase 4: Gemini Migration — Switch LLM Backend from Anthropic Claude to Google Gemini Flash 2.0 - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-21
**Phase:** 04-gemini-migration-switch-llm-backend-from-anthropic-claude-to
**Areas discussed:** Gemini SDK & client setup, Structured output strategy, Image content blocks, Backward compat & env vars

---

## Gemini SDK & Client Setup

### Q1: Which Google Python SDK?

| Option | Description | Selected |
|--------|-------------|----------|
| google-genai | Newer unified SDK, supports Gemini 2.0 Flash natively, clean genai.Client() interface | ✓ |
| google-generativeai | Older SDK, does not cleanly support Gemini 2.0 Flash model IDs | |
| LiteLLM adapter | Wraps Gemini behind LiteLLM — adds heavy dependency, conflicts with Phase 1 decisions | |

**User's choice:** google-genai (Recommended)

### Q2: Model ID string?

| Option | Description | Selected |
|--------|-------------|----------|
| gemini-2.0-flash | Stable alias, resolves to latest stable Flash 2.0 build | ✓ |
| gemini-2.0-flash-001 | Pinned to specific version — may become stale | |
| gemini-2.0-flash-exp | Experimental channel — not production-stable | |

**User's choice:** gemini-2.0-flash (Recommended)

### Q3: Client initialization pattern?

| Option | Description | Selected |
|--------|-------------|----------|
| genai.Client() with GOOGLE_API_KEY | client = genai.Client(api_key=os.environ['GOOGLE_API_KEY']) — same pattern as anthropic.Anthropic() | ✓ |
| configure() global call | genai.configure(api_key=...) — creates implicit global state, harder to test | |

**User's choice:** genai.Client() with GOOGLE_API_KEY (Recommended)

---

## Structured Output Strategy

### Q1: How to enforce 14-column JSON schema?

| Option | Description | Selected |
|--------|-------------|----------|
| response_schema + JSON mode | Pass Pydantic model as response_schema in GenerateContentConfig — clean replacement for tool_use | ✓ |
| Function calling / tool declaration | Declare a Gemini Tool with 14 fields — functionally equivalent but more verbose | |
| Prompt-only JSON instruction | No enforced structure — highest hallucination risk | |

**User's choice:** response_schema + JSON mode (Recommended)

### Q2: Where to define the schema?

| Option | Description | Selected |
|--------|-------------|----------|
| Pydantic model in prompt_builder.py | ClaimVerdict model next to existing VERDICT_TOOL dict — preserves schema ownership | ✓ |
| Inline TypedDict in main.py | Splits schema ownership between files | |
| Keep VERDICT_TOOL dict, convert on the fly | Adds fragile translation layer | |

**User's choice:** Pydantic model in prompt_builder.py (Recommended)

### Q3: How to access parsed response?

| Option | Description | Selected |
|--------|-------------|----------|
| response.parsed | Validated Pydantic model instance — clean, type-safe | ✓ |
| json.loads(response.text) | Bypasses Pydantic validation, needs manual re-validation | |
| response.candidates[0].content.parts[0].text | Low-level, verbose, fragile | |

**User's choice:** response.parsed (Recommended)

---

## Image Content Blocks

### Q1: How to update image_encoder.py?

| Option | Description | Selected |
|--------|-------------|----------|
| Add build_gemini_image_parts() alongside existing function | Keep build_image_blocks() as-is, add new function — minimal churn, tests still pass | ✓ |
| Replace build_image_blocks() entirely | Breaks existing Phase 1 tests | |
| Move image encoding into main.py | Removes abstraction, harder to test | |

**User's choice:** Add Gemini-format builder alongside the existing one (Recommended)

### Q2: What Part type to use?

| Option | Description | Selected |
|--------|-------------|----------|
| types.Part.from_bytes() with base64 decode | Reuses existing encoding path, no extra disk reads | ✓ |
| types.Part.from_uri() with file:// paths | Not portable for cloud evaluation | |
| Upload to Gemini File API first | Extra latency, API calls, file management — overkill for 44 rows | |

**User's choice:** types.Part.from_bytes() with base64 decode (Recommended)

### Q3: Preserve [img_N] label text blocks?

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, keep label text parts | types.Part.from_text('[img_1]') before each image — preserves prompt convention | ✓ |
| No, images only | Drops image ID references used throughout the system prompt | |

**User's choice:** Yes, keep label text parts (Recommended)

---

## Backward Compat & Env Vars

### Q1: ANTHROPIC_API_KEY fallback or hard cut?

| Option | Description | Selected |
|--------|-------------|----------|
| Hard cut to GOOGLE_API_KEY only | Remove all anthropic SDK imports — clean migration | ✓ |
| Keep ANTHROPIC_API_KEY as a fallback | Dual-backend complexity, not warranted for this phase | |

**User's choice:** Hard cut to GOOGLE_API_KEY only (Recommended)

### Q2: What to do with Phase 1 tests?

| Option | Description | Selected |
|--------|-------------|----------|
| Keep Phase 1 tests as-is | Tests don't make API calls — remain valid after migration; new tests only for build_gemini_image_parts() | ✓ |
| Update all tests for Gemini shapes | Could mask regressions | |
| Add a new Gemini test file only | Same outcome as option 1, makes scope explicit (either approach acceptable) | |

**User's choice:** Keep Phase 1 tests as-is (Recommended)

---

## Claude's Discretion

- Exact google-genai exception class names for `TRANSIENT_ERRORS` (equivalent to former `anthropic.RateLimitError`, `APITimeoutError`, etc.)
- Whether to keep `_NeverOverloaded` placeholder pattern or replace with google-genai's actual exception hierarchy
- `max_output_tokens` value in `GenerateContentConfig` (equivalent to current `MAX_TOKENS = 1024`)

## Deferred Ideas

None — discussion stayed within phase scope.
