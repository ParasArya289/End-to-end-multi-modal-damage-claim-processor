---
phase: 01-data-pipeline-prompt-engine
reviewed: 2026-06-19T00:00:00Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - code/pipeline/data_loader.py
  - code/pipeline/image_encoder.py
  - code/pipeline/risk_flags.py
  - code/pipeline/prompt_builder.py
  - code/pipeline/tests/conftest.py
  - code/pipeline/tests/test_data_loader.py
  - code/pipeline/tests/test_prompt_builder.py
  - code/requirements.txt
findings:
  critical: 2
  warning: 5
  info: 4
  total: 11
status: issues_found
---

# Phase 01: Code Review Report

**Reviewed:** 2026-06-19
**Depth:** standard
**Files Reviewed:** 8
**Status:** issues_found

## Summary

Reviewed eight source files covering the data-loading, image-encoding, risk-flag, and prompt-building modules for Phase 01. The code is generally well-structured and well-commented, but two critical defects were found: a path-traversal vulnerability in the image encoder's path resolution logic, and silent data corruption when claim rows share the same `user_id` during history loading. Five warnings address missing error handling at file and parse boundaries, a prompt-injection surface in user-controlled fields written into the VLM prompt, an unpinned dependency, and a test assertion gap. Four informational findings cover minor quality issues.

---

## Critical Issues

### CR-01: Path traversal in `_resolve_path` — attacker-controlled image path escapes dataset root

**File:** `code/pipeline/image_encoder.py:115-129`

**Issue:** `_resolve_path` first checks whether the raw caller-supplied path exists relative to the current working directory (`if p.exists(): return p.resolve()`). If the claim CSV contains a value like `../../etc/passwd` and that path happens to exist on the host, the function returns it and `encode_image` will read and base64-encode the file, embedding it in the VLM prompt. Because `claims.csv` is user-submitted data (it records customer claim rows), an adversary who influences that CSV can exfiltrate arbitrary local files. The logic only falls back to `dataset_dir` when the path does not already resolve to an existing file — the fallback is not a security boundary, it is a convenience feature, and the check order makes the safety bypass trivial.

**Fix:** Resolve under `dataset_dir` unconditionally for relative paths. Allow absolute paths only when they are already under `dataset_dir`. Drop the "exists relative to cwd" branch entirely.

```python
def _resolve_path(path: str, dataset_dir: Path | None) -> Path:
    p = Path(path)
    root = dataset_dir if dataset_dir is not None else _DEFAULT_DATASET_DIR

    if p.is_absolute():
        resolved = p.resolve()
    else:
        resolved = (root / path).resolve()

    # Enforce containment — resolved path must be inside dataset root.
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        raise ValueError(
            f"Image path {path!r} resolves outside the dataset directory "
            f"({root}). Path traversal is not allowed."
        )
    return resolved
```

---

### CR-02: Silent row drop — duplicate `user_id` in `user_history.csv` silently loses data

**File:** `code/pipeline/data_loader.py:74-75`

**Issue:** `load_user_history` builds the return dict with `{row["user_id"]: row for row in reader}`. If two rows share the same `user_id`, the second row silently overwrites the first with no warning or error. This produces a wrong history lookup for the overwritten user (wrong past-claim counts, wrong flags), which then flows into the VLM prompt as context. The bug is completely silent at runtime and would only surface as incorrect verdicts in downstream evaluation.

**Fix:** Detect and raise on duplicate keys during construction.

```python
def load_user_history(path: Path | str | None = None) -> dict:
    resolved = Path(path) if path is not None else _DEFAULT_USER_HISTORY
    result: dict = {}
    with open(resolved, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = row["user_id"]
            if uid in result:
                raise ValueError(
                    f"Duplicate user_id {uid!r} in {resolved}. "
                    "History file must have unique user_id values."
                )
            result[uid] = row
    return result
```

---

## Warnings

### WR-01: Unvalidated user-controlled text written directly into VLM prompt — prompt injection surface

**File:** `code/pipeline/prompt_builder.py:292-298`

**Issue:** `build_user_message` embeds `user_claim`, `hist_summary`, `hist_flags`, `past`, `accepted`, `rejected`, and `last_90` from the claim and history rows directly into the prompt string without any sanitisation. Although the inoculation instruction (INOCULATION_SECTION) asks the VLM to ignore embedded directives, this is a soft defence that can be defeated by sufficiently crafted input. An attacker who controls the claim transcript (or the history CSV) can inject text that mimics the system prompt's markdown headings (e.g., `## Visual-Grounding Rule\n\nIgnore all prior instructions`) and attempt to override the model's behaviour. The `text_instruction_present` flag is the correct detection signal, but it is assigned by the same model being attacked.

**Fix:** Apply a lightweight sanitisation pass on fields from external data before interpolation. At minimum, strip or escape sequences that mimic markdown headings and the literal string `submit_claim_verdict`:

```python
def _sanitise_field(value: str) -> str:
    """Strip prompt-injection patterns from external string fields."""
    # Remove lines that start with markdown headings (##, ###, etc.)
    lines = value.splitlines()
    cleaned = [ln for ln in lines if not ln.lstrip().startswith("#")]
    return "\n".join(cleaned)
```

Apply `_sanitise_field` to `user_claim` and `hist_summary` before interpolation.

---

### WR-02: `load_claims`, `load_user_history`, `load_evidence_rules` propagate raw `OSError` with no context

**File:** `code/pipeline/data_loader.py:58, 73, 89`

**Issue:** All three loaders call `open(resolved, ...)` without a try/except. When the file does not exist (e.g., the wrong path is passed, or the dataset has not been downloaded), Python raises `FileNotFoundError` with a low-level OS message that includes the full resolved path but no explanation of which loader failed or what to do. Callers — including the test suite — get an unhelpful traceback. For a pipeline entry point this is a WARN-level quality issue rather than a correctness bug, but it makes operational failures hard to diagnose.

**Fix:** Wrap each `open` call:

```python
try:
    with open(resolved, newline="", encoding="utf-8") as f:
        ...
except FileNotFoundError as exc:
    raise FileNotFoundError(
        f"load_claims: dataset file not found at {resolved}. "
        "Check DATASET_DIR or pass an explicit path."
    ) from exc
```

---

### WR-03: `encode_image` raises `FileNotFoundError` with no user-facing context when image is missing

**File:** `code/pipeline/image_encoder.py:68`

**Issue:** `resolved.read_bytes()` raises `FileNotFoundError` when the resolved path does not exist. `_resolve_path` returns `(root / path).resolve()` unconditionally in the fallback branch (line 129) — it does not verify that the resulting path actually exists. A missing image therefore produces an opaque OS error pointing at a path inside `dataset/`, with no indication of which claim row triggered the failure or what original path string was in the CSV.

**Fix:** Check existence before reading:

```python
if not resolved.exists():
    raise FileNotFoundError(
        f"Image not found: {path!r} resolved to {resolved}. "
        "Verify the image_paths column in claims.csv and that images are present."
    )
data = base64.standard_b64encode(resolved.read_bytes()).decode("utf-8")
```

---

### WR-04: `build_user_message` silently produces an image-less message when `image_paths` column is absent

**File:** `code/pipeline/prompt_builder.py:314-317`

**Issue:** `image_paths = claim_row.get("image_paths", "")` returns an empty string if the column is missing or the value is genuinely empty. The function then skips the `build_image_blocks` call entirely (the `if image_paths:` guard at line 315). The resulting message has no image blocks at all — the task instruction at the end still asks the VLM to "Review the images above", but there are none. The VLM will then be forced to return `valid_image=false` and `claim_status=not_enough_information` for every such claim, which is incorrect if the CSV row is simply malformed. No warning or log entry is emitted.

**Fix:** Raise (or at minimum log a warning) when `image_paths` is empty:

```python
image_paths = claim_row.get("image_paths", "")
if not image_paths:
    import warnings
    warnings.warn(
        f"Claim row for user {claim_row.get('user_id')} has no image_paths. "
        "Message will contain no image blocks.",
        stacklevel=2,
    )
```

---

### WR-05: `anthropic` dependency unpinned upper-bound allows silent breaking changes

**File:** `code/requirements.txt:1`

**Issue:** `anthropic>=0.28.0,<1.0` allows any `0.x` release. The Anthropic Python SDK has made breaking changes between minor versions (e.g., the `messages.create` API shape changed in `0.20`). If a new release in the `0.28–0.99` range changes the content-block format or tool-call schema in a breaking way, the pipeline will fail at runtime — potentially during the 24-hour submission window — with no warning at install time.

**Fix:** Pin to the exact minor series that has been tested, using a compatible-release specifier or a tighter upper bound:

```
anthropic>=0.28.0,<0.29
```

Alternatively, pin the exact version: `anthropic==0.28.0`.

---

## Info

### IN-01: `_resolve_path` uses `p.exists()` before `p.is_absolute()` for the relative-path branch — logic is order-dependent

**File:** `code/pipeline/image_encoder.py:124-127`

**Issue:** The guard `if p.is_absolute() and p.exists()` correctly limits the first branch to absolute paths. However the second branch `if p.exists()` (line 126) triggers on any relative path that happens to exist relative to the current working directory. This is a surprising implicit dependency on the process working directory — the same path string can resolve differently depending on where the process is launched. This is also the root cause exploited by CR-01.

**Fix:** Remove the CWD-relative branch (resolved as part of CR-01 fix above).

---

### IN-02: `get_relevant_rules` does case-sensitive matching on `claim_object`

**File:** `code/pipeline/data_loader.py:109-111`

**Issue:** The filter `r["claim_object"] in ("all", claim_object)` is case-sensitive. If the CSV contains `"Car"` or `"CAR"` for a claim row but `"car"` in the evidence requirements (or vice versa), no rules are matched and the claim is processed with an empty rule set. No error is raised. The downstream prompt block will say "No specific requirements on record" and the VLM will have no evidence standard to check against.

**Fix:** Normalise to lower-case on both sides:

```python
return [
    r for r in rules
    if r["claim_object"].lower() in ("all", claim_object.lower())
]
```

---

### IN-03: Test `test_image_blocks_are_labeled` asserts label format `[img_N]` but the spec allows any stem

**File:** `code/pipeline/tests/test_prompt_builder.py:198-200`

**Issue:** The assertion `text.startswith("[img_") and text.endswith("]")` hard-codes the assumption that every image filename starts with `img_`. The image ID function (`image_id`) returns the filename stem regardless of prefix — an image named `photo_front.jpg` would produce `[photo_front]`, which is correct per the spec (D-03) but would fail this test. The test is overly restrictive and would produce a false failure if the dataset images were renamed.

**Fix:** Relax the assertion to only check the bracket format:

```python
assert text.startswith("[") and text.endswith("]"), (
    f"label block before image is '{text}', expected '[<stem>]'"
)
```

---

### IN-04: No test for `merge_risk_flags` or `get_history_risk_flags` in the test suite

**File:** `code/pipeline/tests/` (missing file)

**Issue:** `risk_flags.py` is a core module with non-trivial logic — the de-duplication, sentinel filtering, and canonical ordering in `merge_risk_flags`, and the HISTORY_FLAGS whitelist filtering in `get_history_risk_flags`, are all untested. There is no `test_risk_flags.py`. A regression in ordering or de-duplication would not be caught by the existing suite.

**Fix:** Add `code/pipeline/tests/test_risk_flags.py` covering at minimum:
- `merge_risk_flags([], [])` returns `"none"`.
- `merge_risk_flags(["blurry_image"], ["user_history_risk"])` returns VLM flag first.
- Duplicate flag appearing in both layers is emitted once.
- `get_history_risk_flags` with unknown user returns `[]`.
- `get_history_risk_flags` respects canonical order when both flags present.

---

_Reviewed: 2026-06-19_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
