# Phase 04 Plan 02 — Summary: Rewrite main.py to Gemini Backend

**Completed:** 2026-06-21
**Wave:** 2 of 3
**Plan file:** 04-02-PLAN.md

---

## What Was Done

Wave 2 rewrote `code/main.py` from the Anthropic SDK to the Google Gemini SDK in two tasks.

### Task 1: Imports, Constants, TRANSIENT_ERRORS

- Removed `import anthropic`.
- Added `from google import genai`, `from google.genai import types as genai_types`, `from google.genai import errors as genai_errors`, and `import httpx`.
- Extended the `prompt_builder` import to include `ClaimVerdict` (the Pydantic model added in Wave 1).
- Added `from code.pipeline.image_encoder import build_gemini_image_parts` (added in Wave 1).
- Updated `MODEL` constant from `"claude-sonnet-4-6"` to `"gemini-2.0-flash"`.
- Replaced the `_NeverOverloaded` / `_OverloadedError` / `TRANSIENT_ERRORS` pattern with:
  ```python
  _TRANSIENT_STATUS_CODES: frozenset = frozenset([408, 429, 500, 502, 503, 504])
  TRANSIENT_ERRORS: tuple = (
      genai_errors.ClientError,
      genai_errors.ServerError,
      httpx.TimeoutException,
      httpx.ConnectError,
  )
  ```

### Task 2: call_gemini() and main() Updates

**call_gemini() implementation:**

- Renamed `call_claude()` to `call_gemini()`; removed `anthropic.Anthropic` type hint from `client` parameter (now untyped, accepts `genai.Client`).
- Inside the retry loop, builds image Parts via `build_gemini_image_parts(claim_row.get("image_paths", ""))`.
- Constructs user content by calling `build_user_message()` and filtering for `type == "text"` blocks, then assembles them as:
  ```
  leading text Parts + image Parts + tail (task instruction) Part
  ```
  This preserves the ordering specified in the research: history/rules text → images → final task instruction.
- Calls `client.models.generate_content()` with `GenerateContentConfig(system_instruction=..., response_mime_type="application/json", response_schema=ClaimVerdict, max_output_tokens=MAX_TOKENS)`.
- Guards against `response.parsed is None` by raising `ValueError` immediately (non-transient; bypass retry).
- Extracts `raw_dict = response.parsed.model_dump()` and token counts from `response.usage_metadata.prompt_token_count / candidates_token_count`.
- Exception handling:
  - `genai_errors.ClientError` with code 400 or 403 → re-raise immediately (non-transient)
  - `genai_errors.ClientError` (other codes, e.g. 429) → retry
  - `genai_errors.ServerError`, `httpx.TimeoutException`, `httpx.ConnectError` → retry
  - `ValueError` → re-raise immediately

**main() updates:**

- Docstring updated to reference `GOOGLE_API_KEY`.
- `argparse` description updated from "calls Claude API" to "calls Gemini API".
- `if "ANTHROPIC_API_KEY" not in os.environ` → `if "GOOGLE_API_KEY" not in os.environ` with updated error message.
- Client init: `client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])` (no `max_retries` parameter — genai.Client does not have one).
- Call site: `call_claude(...)` → `call_gemini(...)`.
- All other `main()` logic unchanged (auto-resume, JSONL logging, CSV writing, progress output, KeyboardInterrupt handler).

---

## Verification Results

```
syntax ok
MODEL: gemini-2.0-flash
TRANSIENT_ERRORS contains ClientError: True
anthropic absent
128 passed in 0.81s
```

All four checks passed:
- No syntax errors in `code/main.py`
- `MODEL` is `gemini-2.0-flash`
- `TRANSIENT_ERRORS` contains `genai_errors.ClientError`
- Zero `anthropic` or `ANTHROPIC` references remain in `code/main.py`
- All 128 pipeline unit tests pass

---

## Files Changed

- `code/main.py` — full Anthropic-to-Gemini rewrite of imports, constants, `call_gemini()`, and `main()`

## Files NOT Changed (Wave 1, already in place)

- `code/pipeline/prompt_builder.py` — `ClaimVerdict` Pydantic model
- `code/pipeline/image_encoder.py` — `build_gemini_image_parts()`
- `requirements.txt` — `google-genai>=2.9.0,<3.0`
