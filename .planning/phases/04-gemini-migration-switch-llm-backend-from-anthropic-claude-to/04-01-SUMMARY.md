# Phase 4 Plan 01 — Summary

**Executed:** 2026-06-21
**Plan:** 04-01-PLAN.md — Wave 1: ClaimVerdict model, build_gemini_image_parts, requirements.txt

---

## What Was Done

### Task 1: ClaimVerdict Pydantic Model (prompt_builder.py)

Added `from typing import Literal, List` and `from pydantic import BaseModel` imports to `code/pipeline/prompt_builder.py`. Inserted the `ClaimVerdict` class after the `VERDICT_TOOL` dict with exactly 10 required fields and no defaults (per SDK bug #699 constraint):

- `evidence_standard_met: Literal["true", "false"]`
- `evidence_standard_met_reason: str`
- `risk_flags: List[str]`
- `issue_type: Literal["dent", "scratch", "crack", "glass_shatter", "broken_part", "missing_part", "torn_packaging", "crushed_packaging", "water_damage", "stain", "none", "unknown"]`
- `object_part: str`
- `claim_status: Literal["supported", "contradicted", "not_enough_information"]`
- `claim_status_justification: str`
- `supporting_image_ids: List[str]`
- `valid_image: Literal["true", "false"]`
- `severity: Literal["none", "low", "medium", "high", "unknown"]`

Docstring notes that no `Field(default=...)` must be used on any field (SDK bug #699).

### Task 2: build_gemini_image_parts() (image_encoder.py)

Added `build_gemini_image_parts()` to `code/pipeline/image_encoder.py` between `build_image_blocks()` and the private helpers section. The function:

- Lazy-imports `google.genai.types as genai_types` inside the function body
- Splits semicolon-separated `image_paths` string or accepts a pre-split list
- For each path: emits a `genai_types.Part.from_text(text="[<stem>]")` label Part followed by a `genai_types.Part.from_bytes(data=raw_bytes, mime_type=<mime>)` image Part
- Reuses `image_id()`, `_resolve_path()`, and `_MEDIA_TYPE_MAP` from the same module
- Reads raw bytes directly (no base64 encoding — Gemini `from_bytes` takes raw bytes)
- Raises `FileNotFoundError` if a resolved path does not exist

### Task 3: requirements.txt update

Replaced `anthropic>=0.28.0,<1.0` with `google-genai>=2.9.0,<3.0` in `code/requirements.txt`. All other lines unchanged.

---

## Verification Results

### Task 1
```
python -c "from code.pipeline.prompt_builder import ClaimVerdict; print(list(ClaimVerdict.model_fields.keys()))"
# ['evidence_standard_met', 'evidence_standard_met_reason', 'risk_flags', 'issue_type',
#  'object_part', 'claim_status', 'claim_status_justification', 'supporting_image_ids',
#  'valid_image', 'severity']

pytest code/pipeline/tests/test_prompt_builder.py -v -x -q
# 25 passed
```

### Task 2
```
python -c "from code.pipeline.image_encoder import build_gemini_image_parts; print('import ok')"
# import ok

pytest code/pipeline/tests/test_image_encoder_task1.py code/pipeline/tests/test_image_encoder_task2.py -v -x -q
# 22 passed
```

### Task 3
```
grep "google-genai" code/requirements.txt   # google-genai>=2.9.0,<3.0
grep "anthropic" code/requirements.txt      # (no output)
# anthropic absent
```

### Full Suite
```
pytest code/pipeline/tests/ -v --tb=short
# 128 passed in 0.23s

python -c "from code.pipeline.prompt_builder import ClaimVerdict, VERDICT_TOOL; from code.pipeline.image_encoder import build_gemini_image_parts, build_image_blocks; print('all imports OK')"
# all imports OK
```

---

## Issues Encountered

None. All tasks completed cleanly on first attempt. The `google-genai` package was already installed in the environment (`2.9.0`), so the lazy import in `build_gemini_image_parts()` works without any additional installation step.
