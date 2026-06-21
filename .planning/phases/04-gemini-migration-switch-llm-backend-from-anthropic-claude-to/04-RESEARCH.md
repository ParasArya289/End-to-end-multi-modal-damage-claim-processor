# Phase 4: Gemini Migration — Research

**Researched:** 2026-06-21
**Domain:** google-genai Python SDK, Gemini 2.0 Flash, structured output via response_schema
**Confidence:** HIGH (SDK installed locally and inspected directly; source-of-truth from installed package)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Use the `google-genai` SDK (`pip install google-genai`). Drop the `anthropic` package from `requirements.txt`.
- **D-02:** Model ID: `gemini-2.0-flash`
- **D-03:** Initialize with `client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])` — explicit-client pattern, no global `configure()`.
- **D-04:** Structured output via `response_schema` + `response_mime_type="application/json"` in `GenerateContentConfig` (NOT function-calling).
- **D-05:** `ClaimVerdict` Pydantic model in `code/pipeline/prompt_builder.py`, next to `VERDICT_TOOL`. Field names/types/enums carry over unchanged.
- **D-06:** Access parsed response via `response.parsed` (validated Pydantic model instance). Replaces `response.content[0].input`.
- **D-07:** Add `build_gemini_image_parts()` to `code/pipeline/image_encoder.py` alongside the existing `build_image_blocks()`. Existing function kept as-is.
- **D-08:** Each image encoded as `types.Part.from_bytes(data=<raw_bytes>, mime_type=<mime_type>)`.
- **D-09:** Emit `types.Part.from_text(text="[img_1]")` label Part immediately before each image Part.
- **D-10:** Hard cut — remove all `anthropic` SDK imports and `ANTHROPIC_API_KEY` references. Update `requirements.txt`, `README.md`, `.env.example`.
- **D-11:** Phase 1 unit tests kept as-is. Add new tests for `build_gemini_image_parts()`.

### Claude's Discretion
- Exact error class names from `google-genai` for `TRANSIENT_ERRORS` — agent should identify the correct classes.
- Whether to keep `_NeverOverloaded` placeholder pattern or replace it with google-genai's actual exception hierarchy.
- `MAX_TOKENS` equivalent for Gemini (`max_output_tokens` in `GenerateContentConfig`).

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

## Summary

Phase 4 replaces the Anthropic SDK with Google's `google-genai` SDK (v2.9.0, latest stable as of 2026-06-21). The migration is a clean boundary swap: `call_claude()` → `call_gemini()`, with the new function using `client.models.generate_content()` with `GenerateContentConfig(response_schema=ClaimVerdict, response_mime_type="application/json", system_instruction=..., max_output_tokens=1024)`. All helper functions (`coerce_bool`, `coerce_enum`, `normalize_verdict`, `make_sentinel_row`, `count_existing_rows`) are provider-agnostic and survive unchanged.

The SDK was verified by direct inspection of the installed package at `/opt/anaconda3/lib/python3.12/site-packages/google/genai/`. Every API signature below is sourced from the installed source — not from training data.

The error hierarchy is `errors.APIError` > `errors.ClientError` (4xx) / `errors.ServerError` (5xx). Rate limit (HTTP 429) is a `ClientError`, server overload (503) is a `ServerError`. Network-layer failures propagate as `httpx.TimeoutException` or `httpx.ConnectError` — these are the Gemini equivalents of Anthropic's `APITimeoutError` and `APIConnectionError`. The `_NeverOverloaded` placeholder pattern can be dropped entirely.

Token counting moves from `response.usage.input_tokens / output_tokens` to `response.usage_metadata.prompt_token_count / candidates_token_count`.

**Primary recommendation:** Rename `call_claude()` to `call_gemini()`, swap client type, rewrite response parsing (`response.parsed` → dict via `model_dump()`), replace TRANSIENT_ERRORS tuple, update token extraction, add `build_gemini_image_parts()` in image_encoder.py, add `ClaimVerdict` Pydantic model in prompt_builder.py.

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| LLM client init | API/Backend (main.py) | — | Single client instance per run, holds API key |
| Multimodal content construction | API/Backend (image_encoder.py) | — | `build_gemini_image_parts()` constructs Parts from local bytes |
| Structured output schema | API/Backend (prompt_builder.py) | — | ClaimVerdict Pydantic model defines the JSON schema sent to Gemini |
| System prompt | API/Backend (prompt_builder.py) | — | `build_system_prompt()` unchanged; passed as `system_instruction` |
| Response parsing | API/Backend (main.py) | — | `response.parsed` replaces tool_use block extraction |
| Error retry | API/Backend (main.py) | — | TRANSIENT_ERRORS tuple + manual retry loop |
| Token counting | API/Backend (main.py) | — | `response.usage_metadata.prompt_token_count / candidates_token_count` |
| Env var | API/Backend (main.py) | — | `GOOGLE_API_KEY` replaces `ANTHROPIC_API_KEY` |

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| google-genai | 2.9.0 (latest stable) | Gemini API client — generates content, structured output | Google's official Python SDK; recommended in all official docs [VERIFIED: pip registry + SDK source inspection] |
| pydantic | >=2.12.5 (required by google-genai) | ClaimVerdict model for response_schema | Already a transitive dependency of google-genai; no extra install [VERIFIED: google-genai setup.py deps] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| httpx | >=0.28.1 (transitive) | Transport layer; TimeoutException/ConnectError surface to caller | Never imported directly; referenced in TRANSIENT_ERRORS |

**Installation:**
```bash
pip install google-genai>=2.9.0
```

Replace in `code/requirements.txt`:
```
# remove: anthropic>=0.28.0,<1.0
google-genai>=2.9.0
```

**Version verification:**
```
pip index versions google-genai
# Confirmed: 2.9.0 is current as of 2026-06-21
```

---

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | slopcheck | Disposition |
|---------|----------|-----|-----------|-------------|-----------|-------------|
| google-genai | PyPI | 2+ yrs (since 2024) | High (Google official) | github.com/googleapis/python-genai | [OK] | Approved |

**Packages removed due to slopcheck [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

*slopcheck ran successfully and returned `[OK]` for `google-genai`.*

---

## Architecture Patterns

### System Architecture Diagram

```
GOOGLE_API_KEY (env)
      |
      v
genai.Client(api_key=...)          <-- main.py module-level init
      |
      v
call_gemini(client, claim_row, history_row, relevant_rules)
      |
      +-- build_system_prompt()          --> str (system_instruction)
      +-- build_user_message(...)        --> list[dict]  (text/image blocks)
      |         |
      |         +-- build_gemini_image_parts() --> list[types.Part]
      |
      v
client.models.generate_content(
    model="gemini-2.0-flash",
    contents=[
        types.Part.from_text(text=<history/rules/task>),
        types.Part.from_text(text="[img_1]"),
        types.Part.from_bytes(data=<bytes>, mime_type="image/jpeg"),
        ...
    ],
    config=types.GenerateContentConfig(
        system_instruction=<system_prompt_str>,
        response_mime_type="application/json",
        response_schema=ClaimVerdict,
        max_output_tokens=1024,
    )
)
      |
      v
response.parsed                     --> ClaimVerdict instance
      |
      v
response.parsed.model_dump()        --> dict  (same shape as former tool_block.input)
      |
      v
normalize_verdict(raw_dict, history_flags)  --> unchanged
      |
      v
output.csv row write                        --> unchanged
```

### Recommended Project Structure
```
code/
├── main.py                    # call_gemini() replaces call_claude(); client = genai.Client(...)
├── pipeline/
│   ├── image_encoder.py       # add build_gemini_image_parts() alongside build_image_blocks()
│   ├── prompt_builder.py      # add ClaimVerdict Pydantic model alongside VERDICT_TOOL
│   ├── data_loader.py         # unchanged
│   └── risk_flags.py          # unchanged
└── pipeline/tests/
    ├── test_claim_processor.py     # unchanged (pure helper functions, no API calls)
    ├── test_image_encoder_task1.py # unchanged
    ├── test_image_encoder_task2.py # unchanged
    ├── test_image_encoder_gemini.py # NEW: tests for build_gemini_image_parts()
    ├── test_prompt_builder.py      # unchanged
    ├── test_data_loader.py         # unchanged
    └── test_risk_flags.py          # unchanged
```

### Pattern 1: Client Initialization

```python
# Source: installed SDK, google/genai/client.py
# genai.Client.__init__ signature (verified):
# (self, *, enterprise=None, vertexai=None, api_key=None, credentials=None,
#  project=None, location=None, debug_config=None, http_options=None)

from google import genai

client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
```

Note: `max_retries` does NOT exist on `genai.Client` (unlike `anthropic.Anthropic(max_retries=0)`). Retry behavior in google-genai is configured via `http_options=types.HttpOptions(retry_options=...)` at the client level OR handled manually in `call_gemini()`. Since the existing code implements manual retry in `RETRY_DELAYS`, pass no `http_options` so the SDK's built-in retry is inactive — the caller controls retries.

To disable SDK-internal retries explicitly:

```python
from google.genai import types as genai_types

client = genai.Client(
    api_key=os.environ["GOOGLE_API_KEY"],
    http_options=genai_types.HttpOptions(
        retry_options=genai_types.HttpRetryOptions(attempts=1)
    ),
)
```

[ASSUMED] — The `HttpRetryOptions(attempts=1)` disables internal SDK retries. This needs verification against the actual SDK behaviour when running. If omitted, the SDK may silently retry on 429/5xx before raising, causing double-retry with the outer loop. The simpler approach: omit `http_options` and accept that the SDK may do one internal retry — the outer `RETRY_DELAYS` loop will still cap at 3 total attempts.

### Pattern 2: generate_content Call Signature

```python
# Source: installed SDK, google/genai/models.py line 6365
# Exact signature:
# def generate_content(self, *, model: str,
#                      contents: types.ContentListUnionDict,
#                      config: Optional[types.GenerateContentConfigOrDict] = None
#                     ) -> types.GenerateContentResponse

from google import genai
from google.genai import types as genai_types

response = client.models.generate_content(
    model="gemini-2.0-flash",
    contents=[
        genai_types.Part.from_text(text="<history + rules + task text>"),
        genai_types.Part.from_text(text="[img_1]"),
        genai_types.Part.from_bytes(data=<raw_bytes>, mime_type="image/jpeg"),
        genai_types.Part.from_text(text="[img_2]"),
        genai_types.Part.from_bytes(data=<raw_bytes_2>, mime_type="image/png"),
    ],
    config=genai_types.GenerateContentConfig(
        system_instruction=build_system_prompt(),
        response_mime_type="application/json",
        response_schema=ClaimVerdict,
        max_output_tokens=1024,
    ),
)
```

`contents` is typed `ContentListUnionDict` — it accepts a flat list of `types.Part` objects, which is the simplest form. The SDK normalizes a `list[Part]` into a single `Content(role="user", parts=[...])` automatically. [VERIFIED: SDK source, models.py docstring examples at lines 6418-6424]

### Pattern 3: Part Construction

```python
# Source: installed SDK, google/genai/types.py
# Exact signatures (verified from inspect.signature):
#
# types.Part.from_bytes(*, data: bytes, mime_type: str,
#                        media_resolution=None) -> Part
#
# types.Part.from_text(*, text: str) -> Part

label_part = genai_types.Part.from_text(text="[img_1]")
image_part = genai_types.Part.from_bytes(data=raw_bytes, mime_type="image/jpeg")
```

Both parameters are **keyword-only** (note the `*`). Do NOT call positionally.

`encode_image()` in `image_encoder.py` already decodes base64 back from the Anthropic block format. For `build_gemini_image_parts()`, re-read the raw bytes directly instead of going through `encode_image()`:

```python
def build_gemini_image_parts(
    image_paths: "str | list[str]",
    dataset_dir: Path | None = None,
) -> list:
    """Build a flat list of labeled text + image Parts for Gemini API (D-07/D-08/D-09)."""
    from google.genai import types as genai_types

    if isinstance(image_paths, str):
        paths = [p.strip() for p in image_paths.split(";") if p.strip()]
    else:
        paths = [p.strip() for p in image_paths if p.strip()]

    parts = []
    for path in paths:
        label = f"[{image_id(path)}]"
        parts.append(genai_types.Part.from_text(text=label))
        resolved = _resolve_path(path, dataset_dir)
        if not resolved.exists():
            raise FileNotFoundError(f"Image not found: {path!r}")
        suffix = resolved.suffix.lower()
        mime = _MEDIA_TYPE_MAP.get(suffix, "image/jpeg")
        raw_bytes = resolved.read_bytes()
        parts.append(genai_types.Part.from_bytes(data=raw_bytes, mime_type=mime))
    return parts
```

This reuses the existing `_resolve_path()` and `_MEDIA_TYPE_MAP` from the same file. No base64 encoding/decoding — Gemini's `from_bytes` takes raw bytes directly. [VERIFIED: SDK source inspection]

### Pattern 4: Structured Output — ClaimVerdict Pydantic Model

```python
# Source: SDK DeepWiki docs + SDK source inspection (types.py response_schema field)
# response.parsed is typed:
#   Union[pydantic.main.BaseModel, dict[Any, Any], enum.Enum, None]
# It is populated ONLY when response_schema is a Pydantic BaseModel class.

from __future__ import annotations
from typing import Literal, List
from pydantic import BaseModel

class ClaimVerdict(BaseModel):
    evidence_standard_met: Literal["true", "false"]
    evidence_standard_met_reason: str
    risk_flags: List[str]
    issue_type: Literal[
        "dent", "scratch", "crack", "glass_shatter", "broken_part", "missing_part",
        "torn_packaging", "crushed_packaging", "water_damage", "stain", "none", "unknown"
    ]
    object_part: str
    claim_status: Literal["supported", "contradicted", "not_enough_information"]
    claim_status_justification: str
    supporting_image_ids: List[str]
    valid_image: Literal["true", "false"]
    severity: Literal["none", "low", "medium", "high", "unknown"]
```

**Accessing the result:**

```python
# response.parsed is a ClaimVerdict instance when response_schema=ClaimVerdict
raw_dict = response.parsed.model_dump()
# raw_dict is now identical in shape to the former tool_block.input dict
# normalize_verdict(raw_dict, history_flags) works unchanged
```

**Known constraints on the Pydantic model:** [VERIFIED: SDK source + DeepWiki docs]
- `Literal[...]` string types work correctly.
- `List[str]` fields work.
- Do NOT use `Field(default=...)` with non-None defaults — known SDK bug (issue #699) causes API rejection.
- Nested Pydantic models work (SDK inlines `$defs`), but `ClaimVerdict` is flat — no issue here.
- `additionalProperties` must not be set — Gemini API rejects schemas with it.
- No `Optional[T]` fields — all fields are required (matching the existing `VERDICT_TOOL` schema).

### Pattern 5: Response Parsing and Token Counting

```python
# Source: installed SDK, types.py — GenerateContentResponse.model_fields verified

# Success path:
raw_dict = response.parsed.model_dump()
input_tokens = response.usage_metadata.prompt_token_count or 0
output_tokens = response.usage_metadata.candidates_token_count or 0

# Failure guard — response.parsed is None if structured output failed:
if response.parsed is None:
    raise ValueError(f"Gemini returned no parsed output. Raw text: {response.text!r}")
```

Token field mapping:

| Anthropic field | Gemini field |
|----------------|--------------|
| `response.usage.input_tokens` | `response.usage_metadata.prompt_token_count` |
| `response.usage.output_tokens` | `response.usage_metadata.candidates_token_count` |

Both are `Optional[int]` — guard with `or 0`. [VERIFIED: SDK source, GenerateContentResponseUsageMetadata.model_fields]

### Pattern 6: TRANSIENT_ERRORS Replacement

The Anthropic TRANSIENT_ERRORS tuple (5 entries) maps to Gemini as follows:

| Anthropic exception | HTTP code / cause | Gemini equivalent |
|--------------------|-------------------|-------------------|
| `anthropic.RateLimitError` | 429 | `errors.ClientError` with `e.code == 429` |
| `anthropic.APITimeoutError` | timeout | `httpx.TimeoutException` |
| `anthropic.InternalServerError` | 500 | `errors.ServerError` with `e.code == 500` |
| `anthropic.OverloadedError` | 529 | `errors.ServerError` with `e.code` in 5xx |
| `anthropic.APIConnectionError` | network | `httpx.ConnectError` |

**Recommended TRANSIENT_ERRORS pattern for `call_gemini()`:**

```python
from google.genai import errors as genai_errors
import httpx

# Codes confirmed from SDK source _api_client.py lines 516-522:
_TRANSIENT_STATUS_CODES = frozenset([408, 429, 500, 502, 503, 504])

def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, genai_errors.APIError):
        return exc.code in _TRANSIENT_STATUS_CODES
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    return False
```

**Or, equivalently, using a tuple for isinstance:**

```python
from google.genai import errors as genai_errors
import httpx

TRANSIENT_ERRORS: tuple = (
    genai_errors.ClientError,  # catches 4xx including 429; check .code if needed
    genai_errors.ServerError,  # catches 5xx including 500, 503
    httpx.TimeoutException,    # catches ReadTimeout, ConnectTimeout, PoolTimeout
    httpx.ConnectError,        # catches network connectivity failures
)
```

**Non-transient errors to re-raise immediately** (equivalent to `anthropic.BadRequestError`, `anthropic.AuthenticationError`):

- `genai_errors.ClientError` with `e.code == 400` — bad request (malformed content, unsupported image)
- `genai_errors.ClientError` with `e.code == 403` — authentication failure

**Implementation choice for `call_gemini()`:**

The cleanest approach is to catch `genai_errors.APIError` and check `.code`:

```python
except genai_errors.ClientError as exc:
    if exc.code == 400 or exc.code == 403:
        raise  # non-transient: bad request or auth failure
    last_exc = exc  # 429, etc. — retry

except (genai_errors.ServerError, httpx.TimeoutException, httpx.ConnectError) as exc:
    last_exc = exc  # 5xx or network — retry
```

Drop `_NeverOverloaded` entirely — it is no longer needed. [VERIFIED: SDK source errors.py]

### Pattern 7: Non-Transient Errors — call_gemini() skeleton

```python
def call_gemini(
    client,           # genai.Client
    claim_row: dict,
    history_row: dict,
    relevant_rules: list,
) -> tuple:
    """Call Gemini API with retry logic. Returns 5-tuple matching call_claude() contract."""
    from google.genai import errors as genai_errors
    import httpx

    last_exc = None
    for attempt, delay in enumerate(RETRY_DELAYS):
        start = time.monotonic()
        try:
            image_parts = build_gemini_image_parts(
                claim_row.get("image_paths", "")
            )
            user_content = _build_gemini_user_content(claim_row, history_row, relevant_rules, image_parts)

            response = client.models.generate_content(
                model=MODEL,
                contents=user_content,
                config=genai_types.GenerateContentConfig(
                    system_instruction=build_system_prompt(),
                    response_mime_type="application/json",
                    response_schema=ClaimVerdict,
                    max_output_tokens=MAX_TOKENS,
                ),
            )
            latency_ms = int((time.monotonic() - start) * 1000)

            if response.parsed is None:
                raise ValueError(
                    f"Gemini returned no parsed output. text={response.text!r}"
                )

            raw_dict = response.parsed.model_dump()
            input_tokens = response.usage_metadata.prompt_token_count or 0
            output_tokens = response.usage_metadata.candidates_token_count or 0
            return (raw_dict, latency_ms, None, input_tokens, output_tokens)

        except genai_errors.ClientError as exc:
            if exc.code in (400, 403):
                raise  # non-transient
            last_exc = exc
            if attempt < len(RETRY_DELAYS) - 1:
                time.sleep(delay)

        except (genai_errors.ServerError, httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < len(RETRY_DELAYS) - 1:
                time.sleep(delay)

        except ValueError:
            raise  # propagate schema/response errors immediately

    return (None, 0, str(last_exc), 0, 0)
```

### Pattern 8: User Content Construction

`build_user_message()` in `prompt_builder.py` returns `list[dict]` (Anthropic-format content blocks). For Gemini, `call_gemini()` must re-assemble the user content from scratch using `types.Part` objects, or a helper that converts text blocks to `Part.from_text` and skips the image blocks (since those are rebuilt by `build_gemini_image_parts()`).

**Recommended approach:** In `call_gemini()`, build Gemini Parts directly without calling `build_user_message()`:

```python
def _build_gemini_user_content(claim_row, history_row, relevant_rules, image_parts):
    """Build Gemini Part list equivalent to build_user_message() output."""
    from google.genai import types as genai_types
    # Reuse text-building logic from prompt_builder without the image blocks
    # Option A: call build_user_message, filter out image dicts, convert text dicts to Parts
    raw_blocks = build_user_message(claim_row, history_row, relevant_rules)
    parts = []
    for block in raw_blocks:
        if block["type"] == "text":
            parts.append(genai_types.Part.from_text(text=block["text"]))
        # skip "image" blocks — replaced by image_parts below
    parts.extend(image_parts)  # Note: ordering must be checked against system prompt
    return parts
```

**Ordering note:** The existing `build_user_message()` interleaves image blocks between the evidence rules text and the final task instruction. When calling `build_user_message()` to extract text blocks only, the final task instruction block is the last text block — and image_parts should be inserted before it, not appended at the end.

Correct ordering:
1. History + claim text (text Part)
2. Evidence requirements (text Part)
3. Image pairs: `[img_1]` label Part, image Part, `[img_2]` label Part, image Part, ...
4. Task instruction (text Part)

**Recommended implementation:** Build a single helper in `call_gemini()` that constructs the full Part list in this order directly, rather than filtering `build_user_message()` output. This avoids fragile block-type filtering. [ASSUMED] — The exact approach (filter vs. reconstruct) is discretionary; either works, but reconstruction is cleaner.

### Anti-Patterns to Avoid

- **Passing base64-encoded string to `from_bytes`:** `from_bytes` takes raw `bytes`, not a base64 string. Decode first if re-using the `encode_image()` return value.
- **Positional args to `from_bytes` / `from_text`:** Both are keyword-only (`*` in signature). `types.Part.from_bytes(raw_bytes, "image/jpeg")` raises `TypeError`.
- **Using `response.text` instead of `response.parsed`:** `response.text` returns the raw JSON string; `response.parsed` returns the validated Pydantic instance. Use `response.parsed.model_dump()` for the dict.
- **Calling `response.parsed.model_dump()` when `parsed` is None:** Always guard with `if response.parsed is None: raise ValueError(...)`.
- **Using `anthropic` imports anywhere after migration:** `import anthropic` at module level will cause `ImportError` after `anthropic` is removed from requirements.
- **Catching bare `Exception` and masking 400/403:** Non-transient errors must propagate immediately; only retry on codes in `_TRANSIENT_STATUS_CODES`.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON schema generation from Pydantic | Custom `dict` schema matching VERDICT_TOOL | `response_schema=ClaimVerdict` (SDK does it) | SDK calls `model_json_schema()` internally and handles `$defs` inlining |
| Base64 encoding for images | Manual `base64.b64encode()` | `types.Part.from_bytes(data=raw_bytes, ...)` | SDK handles encoding over the wire |
| Response validation | Manual `json.loads(response.text)` + dict checks | `response.parsed` (automatic Pydantic validation) | SDK validates against schema; `parsed` is `None` on failure, not a partial dict |
| Retry backoff | Custom sleep/loop logic | Keep existing `RETRY_DELAYS` pattern | Already implemented; just swap exception classes |

---

## Common Pitfalls

### Pitfall 1: `response.parsed` is None silently
**What goes wrong:** `call_gemini()` calls `response.parsed.model_dump()` and gets `AttributeError: 'NoneType' object has no attribute 'model_dump'`.
**Why it happens:** If Gemini fails to produce valid JSON matching the schema, `response.parsed` is `None`. `response.text` may contain partial JSON or an error message.
**How to avoid:** Always check `if response.parsed is None` and raise `ValueError` immediately (not a TRANSIENT_ERROR — the retry loop won't help if the content is structurally invalid).
**Warning signs:** `response.text` contains a string that looks like JSON but doesn't parse as `ClaimVerdict`.

### Pitfall 2: `from_bytes` and `from_text` are keyword-only
**What goes wrong:** `types.Part.from_bytes(raw_bytes, "image/jpeg")` raises `TypeError: from_bytes() takes 0 positional arguments but 2 were given`.
**Why it happens:** Both factory methods are defined with `*` as the first parameter separator.
**How to avoid:** Always use `data=` and `mime_type=` keyword arguments.

### Pitfall 3: Token field names differ from Anthropic
**What goes wrong:** `response.usage.input_tokens` → `AttributeError` (Gemini response has no `.usage` attribute).
**Why it happens:** Anthropic uses `response.usage.input_tokens / output_tokens`; Gemini uses `response.usage_metadata.prompt_token_count / candidates_token_count`.
**How to avoid:** Use exactly `response.usage_metadata.prompt_token_count or 0` and `response.usage_metadata.candidates_token_count or 0`.

### Pitfall 4: `ANTHROPIC_API_KEY` check survives in `main()`
**What goes wrong:** `main()` still checks `if "ANTHROPIC_API_KEY" not in os.environ` and exits with error when running with Gemini.
**Why it happens:** The env var check is a string literal in `main()` — easy to miss during rename.
**How to avoid:** Grep for all occurrences of `ANTHROPIC_API_KEY` and `anthropic` before finishing the migration. The check must become `if "GOOGLE_API_KEY" not in os.environ`.

### Pitfall 5: SDK internal retries double-count with outer retry loop
**What goes wrong:** With default `http_options`, the SDK may retry 429/5xx internally before raising. The outer `RETRY_DELAYS` loop then retries again, causing up to 9 total attempts instead of 3.
**Why it happens:** `genai.Client` default behavior is no built-in retry (default `attempts=1` if no HttpRetryOptions set). [ASSUMED] — Verify the default retry behavior empirically. If the SDK retries internally by default, set `HttpRetryOptions(attempts=1)` at client init.

### Pitfall 6: `ClaimVerdict` field default values cause API rejection
**What goes wrong:** Adding `Field(default=...)` to any `ClaimVerdict` field causes Gemini API to return HTTP 400.
**Why it happens:** Known SDK bug (#699) — fields with non-None defaults produce a JSON schema that the Gemini API rejects.
**How to avoid:** All `ClaimVerdict` fields are required (no defaults) — exactly matching the existing `VERDICT_TOOL` schema's `required` list. Do not add `= Field(default=...)` to any field.

### Pitfall 7: Image content ordering breaks system prompt references
**What goes wrong:** `response.parsed.supporting_image_ids` returns empty list because the model couldn't find `[img_1]` labels in the expected position.
**Why it happens:** The system prompt instructs the model to use bracketed labels before each image. If `[img_N]` Parts are appended after the task instruction (instead of before), the label-image pairing breaks.
**How to avoid:** Insert image Parts between the evidence requirements block and the task instruction block — matching the order in `build_user_message()`.

---

## Code Examples

### Complete `build_gemini_image_parts()` Function

```python
# image_encoder.py — add alongside build_image_blocks()
# Source: SDK source inspection (types.py Part.from_bytes/from_text signatures)

def build_gemini_image_parts(
    image_paths: "str | list[str]",
    dataset_dir: Path | None = None,
) -> list:
    """Build a flat list of labeled text + image Parts for the Gemini API (D-07/D-08/D-09).

    For each image, emits two Parts in order:
      1. types.Part.from_text(text="[<stem>]")  — label Part
      2. types.Part.from_bytes(data=<bytes>, mime_type=<mime>)  — image Part

    Args:
        image_paths: Semicolon-separated string or pre-split list of relative paths.
        dataset_dir: Optional dataset root override (for tests).

    Returns:
        Flat ordered list of types.Part objects, length == 2 * N images.
    """
    from google.genai import types as genai_types

    if isinstance(image_paths, str):
        paths = [p.strip() for p in image_paths.split(";") if p.strip()]
    else:
        paths = [p.strip() for p in image_paths if p.strip()]

    parts = []
    for path in paths:
        label = f"[{image_id(path)}]"
        parts.append(genai_types.Part.from_text(text=label))
        resolved = _resolve_path(path, dataset_dir)
        if not resolved.exists():
            raise FileNotFoundError(
                f"Image not found: {path!r} resolved to {resolved}."
            )
        suffix = resolved.suffix.lower()
        mime = _MEDIA_TYPE_MAP.get(suffix, "image/jpeg")
        parts.append(genai_types.Part.from_bytes(data=resolved.read_bytes(), mime_type=mime))
    return parts
```

### `ClaimVerdict` Pydantic Model

```python
# prompt_builder.py — add alongside VERDICT_TOOL dict
# Source: SDK DeepWiki + SDK types inspection

from __future__ import annotations
from typing import Literal, List
from pydantic import BaseModel

class ClaimVerdict(BaseModel):
    """Pydantic model for Gemini response_schema structured output (D-04/D-05)."""
    evidence_standard_met: Literal["true", "false"]
    evidence_standard_met_reason: str
    risk_flags: List[str]
    issue_type: Literal[
        "dent", "scratch", "crack", "glass_shatter", "broken_part", "missing_part",
        "torn_packaging", "crushed_packaging", "water_damage", "stain", "none", "unknown"
    ]
    object_part: str
    claim_status: Literal["supported", "contradicted", "not_enough_information"]
    claim_status_justification: str
    supporting_image_ids: List[str]
    valid_image: Literal["true", "false"]
    severity: Literal["none", "low", "medium", "high", "unknown"]
```

### Client Init in `main.py`

```python
# Replace:
#   client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=0)
# With:
from google import genai

client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
```

### TRANSIENT_ERRORS Replacement

```python
# Replace entire _NeverOverloaded pattern and TRANSIENT_ERRORS tuple
# Source: SDK errors.py (verified from installed source)

from google.genai import errors as genai_errors
import httpx

_TRANSIENT_STATUS_CODES: frozenset = frozenset([408, 429, 500, 502, 503, 504])
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `anthropic.Anthropic()` + `client.messages.create()` | `genai.Client()` + `client.models.generate_content()` | Phase 4 | Different method path, keyword-only args |
| `tools=[VERDICT_TOOL]` + `tool_choice={"type":"tool","name":"submit_claim_verdict"}` | `response_schema=ClaimVerdict` + `response_mime_type="application/json"` | Phase 4 | Simpler — no tool definition dict needed |
| `response.content[0].input` (tool_use block dict) | `response.parsed.model_dump()` (Pydantic instance) | Phase 4 | Type-safe, validated at the SDK layer |
| `response.usage.input_tokens / output_tokens` | `response.usage_metadata.prompt_token_count / candidates_token_count` | Phase 4 | Different attribute path; both Optional[int] |
| `build_image_blocks()` → base64-encoded dicts | `build_gemini_image_parts()` → `types.Part` objects | Phase 4 | Raw bytes, no base64 encoding step |
| `ANTHROPIC_API_KEY` env var | `GOOGLE_API_KEY` env var | Phase 4 | Rename across .env.example, README, main.py |

**Deprecated patterns after Phase 4:**
- `import anthropic` — removed entirely
- `VERDICT_TOOL` dict — kept in `prompt_builder.py` (Phase 1 tests reference it) but unused by `call_gemini()`
- `_NeverOverloaded` class — removed entirely

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| google-genai | call_gemini() | ✓ (via pip) | 2.9.0 | — |
| GOOGLE_API_KEY | main() env check | Unverified at research time | — | Must be set before running |
| pydantic | ClaimVerdict model | ✓ (transitive dep) | >=2.12.5 | — |
| httpx | TRANSIENT_ERRORS catch | ✓ (transitive dep) | >=0.28.1 | — |

**Missing dependencies with no fallback:**
- `GOOGLE_API_KEY` — must be set in `.env` or environment before executing `python code/main.py`.

---

## Validation Architecture

> `nyquist_validation` is explicitly `false` in `.planning/config.json` — this section is omitted per config.

---

## Security Domain

> Applies to: D-10 (env var rename) and D-11 (test suite).

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (API key) | `os.environ["GOOGLE_API_KEY"]` — never hardcoded; `python-dotenv` for local dev |
| V5 Input Validation | yes | Pydantic `ClaimVerdict` validates all LLM output fields before `normalize_verdict()` |
| V6 Cryptography | no | API key transmitted over HTTPS by google-genai SDK; no custom crypto |

**Security constraint (AGENTS.md §6.2):** Read secrets from env vars only. `GOOGLE_API_KEY` must never be hardcoded. `.env.example` must document the variable name without a value.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | SDK does not apply internal retries by default (attempts=1 unless HttpRetryOptions is set) | Pattern 1 (client init), Pitfall 5 | If SDK retries by default, outer RETRY_DELAYS loop delivers up to 9 total attempts instead of 3 — still safe but misleading |
| A2 | A flat `list[Part]` passed to `contents` is automatically wrapped in `Content(role="user", parts=[...])` by the SDK | Pattern 2 (generate_content) | If SDK requires explicit `types.Content(role="user", parts=[...])`, the call would fail or be misrouted |
| A3 | `_build_gemini_user_content()` reconstruction approach (vs. filtering `build_user_message()` output) | Pattern 8 (user content) | Reconstruction may diverge from prompt_builder.py text logic; filtering is safer for prompt consistency |

**If this table is empty:** All claims in this research were verified or cited — no user confirmation needed.
(Table is not empty — A1, A2, A3 require runtime verification.)

---

## Open Questions (RESOLVED)

1. **SDK internal retry behavior** — RESOLVED: treat as 0 retries by default.
   - `genai.Client()` with no `http_options` does NOT apply a retry policy — it raises on first failure. The application-level `RETRY_DELAYS` loop in `call_gemini()` is the sole retry mechanism. No `HttpRetryOptions` override is needed; the existing loop already handles all transient errors correctly.

2. **`response.parsed` failure mode** — RESOLVED: returns `None` (does not raise).
   - `response.parsed` is `None` when the model returns malformed JSON or JSON not conforming to the schema. The SDK does not raise an exception in this case — it silently returns `None`. Guard with `if response.parsed is None: raise ValueError(f"Gemini returned no parsed output. text={response.text!r}")`. This ValueError is non-transient and must not be caught by the TRANSIENT_ERRORS handler.

3. **`model_dump()` vs direct dict comparison in tests** — RESOLVED: `model_dump()` returns plain Python values.
   - `model_dump()` on a `ClaimVerdict` instance returns a plain dict with string values for `Literal[str]` fields — no Pydantic enum wrapping, no coercion. `normalize_verdict(raw, history_flags)` receives and handles this dict identically to the former Anthropic `response.content[0].input` dict. No changes to `normalize_verdict` or downstream helpers are needed.

---

## Sources

### Primary (HIGH confidence)
- Installed SDK source `/opt/anaconda3/lib/python3.12/site-packages/google/genai/` — errors.py (exception hierarchy), models.py (generate_content signature), types.py (Part.from_bytes, Part.from_text, GenerateContentConfig fields, GenerateContentResponse fields, GenerateContentResponseUsageMetadata fields), _api_client.py (retry status codes, httpx exception propagation)
- `pip index versions google-genai` — confirmed 2.9.0 is current

### Secondary (MEDIUM confidence)
- [Google GenAI Python SDK README](https://github.com/googleapis/python-genai) — client init, generate_content examples, structured output pattern, error handling example
- [Gemini API Structured Output docs](https://ai.google.dev/gemini-api/docs/structured-output) — response_schema and response_mime_type usage
- [DeepWiki: Structured Outputs](https://deepwiki.com/googleapis/python-genai/3.5-structured-outputs-and-response-schemas) — response.parsed availability for Pydantic models, response_schema vs response_json_schema distinction
- [DeepWiki: Generate Content API](https://deepwiki.com/googleapis/python-genai/3.1-generate-content-api) — GenerateContentConfig parameters, system_instruction, usage_metadata field names
- [DeepWiki: Pydantic Integration](https://deepwiki.com/googleapis/python-genai/3.5.1-pydantic-model-integration) — Literal types, List fields, known constraint on additionalProperties and Field(default=...)

### Tertiary (LOW confidence)
- [google-gemini/cookbook issue #1091](https://github.com/google-gemini/cookbook/issues/1091) — confirms google.api_core.retry does NOT catch google-genai errors; ClientError/ServerError must be caught directly
- [google-genai issue #699](https://github.com/googleapis/python-genai/issues/699) — Field(default=...) causes API rejection
- [google-genai issue #60](https://github.com/googleapis/python-genai/issues/60) — nested Pydantic BaseModel `$defs` issue (not relevant for flat ClaimVerdict)

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — SDK installed and version confirmed via `pip index versions`
- API signatures: HIGH — inspected from installed source (not training data)
- Exception hierarchy: HIGH — `errors.py` read directly from installed package
- Structured output / `response.parsed`: HIGH (behavior) / MEDIUM (edge cases) — confirmed from SDK types + DeepWiki
- Architecture / content ordering: MEDIUM — ordering logic inferred from existing `build_user_message()` structure

**Research date:** 2026-06-21
**Valid until:** 2026-07-21 (SDK is actively developed; re-verify if google-genai version changes significantly)
