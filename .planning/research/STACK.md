# Technology Stack Research

**Project:** Multi-Modal Damage Claim Verification
**Researched:** 2026-06-19
**Confidence:** HIGH for SDK/API patterns (direct knowledge of anthropic SDK ≥0.28); MEDIUM for cost estimates (pricing subject to change)

---

## 1. VLM Client Library — anthropic SDK vs openai SDK

**Recommendation: `anthropic` SDK (Python), pinned to `>=0.28,<1.0`.**

### Why anthropic SDK wins for this project

The `anthropic` Python SDK has first-class support for multi-image vision in a single message. The content block model is explicit and unambiguous: you construct a list of `{"type": "image", ...}` and `{"type": "text", ...}` blocks in a single `user` message. There is no wrapper gymnastics needed.

The OpenAI SDK also supports vision via `gpt-4o`, but:

- You are already targeting `claude-sonnet-4-6`, which is an Anthropic model. Using the OpenAI SDK to call Anthropic would require a compatibility shim or Bedrock/Vertex routing — unnecessary complexity for a hackathon.
- Claude's tool_use structured output is more reliable than OpenAI's `response_format` for free-form JSON with nested arrays (risk_flags list, supporting_image_ids list). Claude tool_use forces field-by-field adherence to the input schema; OpenAI's `response_format: json_object` is a softer constraint.
- The anthropic SDK's `message.content[0].input` pattern for tool_use returns a Python dict directly — no `json.loads()` needed.

**Do NOT use:**
- `openai` SDK as the primary client — wrong model family, adds a dependency that contributes nothing.
- `litellm` — useful for multi-provider but adds abstraction overhead that makes debugging harder; unnecessary for a single-model system.
- `langchain` / `langchain-anthropic` — massive dependency tree, prompt templating overhead not needed, hides the raw API call which makes structured output harder to control precisely.

### Installation

```
anthropic>=0.28.0
```

No other VLM client library needed.

---

## 2. Structured Output from Claude — Tool Use Pattern

**Recommendation: Use `tool_use` (function calling), NOT free-form JSON in the prompt.**

### Why tool_use beats alternatives

| Approach | Reliability | Effort | Verdict |
|----------|-------------|--------|---------|
| `tool_use` with full JSON schema | HIGH — Claude is constrained to emit valid JSON matching the schema | Medium setup, one-time | **Use this** |
| Pydantic schema pasted in system prompt + `response.text` | LOW — Claude may add prose, use wrong field names, omit optionals | Low setup, brittle | Do not use |
| `response_format: json_object` (OpenAI only) | N/A — not a Claude feature | N/A | Not applicable |
| XML tags + regex extraction | LOW-MEDIUM — fragile, breaks on nested structures | High maintenance | Do not use |

### Correct tool_use pattern for this project

Define one tool called `submit_claim_verdict` with a JSON schema that exactly mirrors the 14 output columns. Pass it as `tools=[...]` and set `tool_choice={"type": "tool", "name": "submit_claim_verdict"}` to force Claude to always call the tool (never emit free text).

```python
import anthropic

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

VERDICT_TOOL = {
    "name": "submit_claim_verdict",
    "description": "Submit structured verdict for a damage claim after inspecting all evidence.",
    "input_schema": {
        "type": "object",
        "properties": {
            "evidence_standard_met": {
                "type": "string",
                "enum": ["true", "false"]
            },
            "evidence_standard_met_reason": {"type": "string"},
            "risk_flags": {
                "type": "array",
                "items": {"type": "string"}
            },
            "issue_type": {"type": "string"},
            "object_part": {"type": "string"},
            "claim_status": {
                "type": "string",
                "enum": ["supported", "contradicted", "not_enough_information"]
            },
            "claim_status_justification": {"type": "string"},
            "supporting_image_ids": {
                "type": "array",
                "items": {"type": "string"}
            },
            "valid_image": {
                "type": "string",
                "enum": ["true", "false"]
            },
            "severity": {
                "type": "string",
                "enum": ["none", "low", "medium", "high", "unknown"]
            }
        },
        "required": [
            "evidence_standard_met", "evidence_standard_met_reason",
            "risk_flags", "issue_type", "object_part", "claim_status",
            "claim_status_justification", "supporting_image_ids",
            "valid_image", "severity"
        ]
    }
}

response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    tools=[VERDICT_TOOL],
    tool_choice={"type": "tool", "name": "submit_claim_verdict"},
    system=SYSTEM_PROMPT,
    messages=[{"role": "user", "content": content_blocks}]
)

# Extract result — always a dict, no json.loads needed
verdict = response.content[0].input
```

The `tool_choice={"type": "tool", "name": "submit_claim_verdict"}` is critical. Without it, Claude may emit a text response instead of calling the tool when it is uncertain. Forcing the tool call means you always get structured output, and Claude encodes uncertainty in the field values (e.g., `claim_status: "not_enough_information"`, `severity: "unknown"`) rather than in prose.

### What NOT to do

- Do not use `tool_choice={"type": "auto"}` — Claude may return text instead of a tool call on ambiguous cases.
- Do not use `tool_choice={"type": "any"}` without naming the specific tool — if you later add a second tool, behavior becomes nondeterministic.
- Do not parse `response.content[0].text` for JSON — this path only exists when tool_use is not forced.

---

## 3. Image Encoding — Base64 vs URL

**Recommendation: Base64 encode local files. Do not use URLs for local filesystem images.**

### API behavior (HIGH confidence)

Claude's vision API accepts two source types per image block:

```
{"type": "base64", "media_type": "image/jpeg", "data": "<b64string>"}
{"type": "url", "url": "https://..."}
```

For local files, URL is not an option — Anthropic's servers cannot reach `file://` paths or `localhost`. Base64 is the only viable approach.

### Correct encoding pattern

```python
import base64
from pathlib import Path

def encode_image(image_path: str) -> dict:
    path = Path(image_path)
    suffix = path.suffix.lower()
    media_type_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    media_type = media_type_map.get(suffix, "image/jpeg")
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": data,
        }
    }
```

### Building the multi-image content block

For a claim with N images (1–3 in this dataset), build the content list as:

```python
content_blocks = []
for i, img_path in enumerate(image_paths):
    content_blocks.append(encode_image(img_path))
    content_blocks.append({
        "type": "text",
        "text": f"[Image {i+1} — ID: img_{i+1}]"
    })
# Then append the main instruction text block
content_blocks.append({"type": "text", "text": prompt_text})
```

Labeling each image with its ID (img_1, img_2, img_3) before the image block is important because the output schema asks Claude to populate `supporting_image_ids`. Without explicit labels, Claude cannot reliably reference which specific image supported the verdict.

### Image size limits (HIGH confidence as of August 2025)

- Maximum image size: 5 MB per image after base64 encoding
- Maximum images per request: 20
- Supported formats: JPEG, PNG, GIF, WebP
- The dataset images appear to be standard camera/phone photos; resize to ≤1568px on the long edge before encoding if file sizes are large — Claude's vision does not benefit from images larger than 1568px and the cost increases with pixel count

### Do NOT use

- URL source type for local files — Anthropic's API cannot fetch `file://` paths
- Pillow/PIL for resizing unless images actually exceed limits — adds dependency for no benefit on typical phone photos that are already under 5MB

---

## 4. CSV Processing — csv module vs pandas

**Recommendation: Python standard library `csv` module only. Do not import pandas.**

### Rationale

| Factor | `csv` module | `pandas` |
|--------|-------------|---------|
| Import time | ~0ms | ~300–500ms |
| Dependency | stdlib, zero install | ~30MB install, numpy transitive dep |
| For 44 rows | Trivially fast | Same speed, more overhead |
| Column access | `row["user_id"]` with DictReader | `df["user_id"]` |
| Output writing | `csv.DictWriter` | `df.to_csv()` |
| Type coercion | Manual (strings by default, which is fine) | Automatic (can cause silent type issues with boolean-string columns like "true"/"false") |

The dataset has 44 claims rows and 48 user history rows — this is not a data processing problem, it is a record iteration problem. Pandas adds nothing except startup latency and a transitive NumPy dependency.

For user history lookups, a simple dict built at startup is sufficient:

```python
import csv

def load_user_history(path: str) -> dict:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {row["user_id"]: row for row in reader}
```

For evidence requirements, similarly load into a dict keyed by `(claim_object, applies_to)` or just keep as a list of dicts and filter — with 11 rows it does not matter.

### Do NOT use

- `pandas` — zero benefit for this row count, adds install overhead and potential pandas-specific boolean/string coercion bugs (the output uses string "true"/"false" not Python `True/False`, and pandas may silently convert these).
- `polars` — same argument, heavier than csv module for this use case.

---

## 5. Evaluation Metrics

**Recommendation: Field-level exact-match accuracy + macro-averaged F1 for categorical fields + confusion matrix for claim_status.**

### Output schema has three field types

| Type | Fields | Metric |
|------|--------|--------|
| Binary string enum | `evidence_standard_met`, `valid_image` | Accuracy, Binary F1 |
| Multi-class enum | `claim_status`, `severity` | Accuracy, Macro F1, Confusion matrix |
| Free-text | `evidence_standard_met_reason`, `claim_status_justification`, `issue_type`, `object_part` | Exact match (strict), or skip for v1 |
| Multi-value list serialized as string | `risk_flags`, `supporting_image_ids` | Exact set match (order-independent) |

### Recommended metric set

**Primary metrics (include in evaluation_report.md):**

1. `claim_status` accuracy — the single most important column; report as overall accuracy + per-class precision/recall/F1 using `sklearn.metrics.classification_report`.
2. `evidence_standard_met` accuracy — binary, report accuracy + F1.
3. `severity` accuracy — 5-class enum, report macro F1 (imbalanced classes, macro is appropriate).
4. `valid_image` accuracy — binary.
5. `risk_flags` set match — for each row, parse semicolon-separated flags into a set, compare sets; report exact set accuracy and per-flag presence F1.

**Secondary metrics (report but don't over-optimize for):**

6. `issue_type` exact match — free text but low-cardinality in practice (dent, scratch, crack, broken_part, water_damage, etc.).
7. `object_part` exact match — similarly low-cardinality (rear_bumper, windshield, door, screen, etc.).

**Do NOT use:**
- BLEU/ROUGE for justification fields — this is a structured classification system, not a generation benchmark. These metrics are meaningless here.
- Weighted F1 for `claim_status` — the dataset is small (20 sample rows) and class distribution is unknown; macro F1 is fairer.

### Implementation

Use `sklearn.metrics` only. No need for a heavier evaluation framework.

```
scikit-learn>=1.3.0
```

```python
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)

# claim_status
print(classification_report(y_true_status, y_pred_status,
      labels=["supported", "contradicted", "not_enough_information"]))

# risk_flags — set-based exact match
def flags_match(pred_str: str, true_str: str) -> bool:
    parse = lambda s: set(x.strip() for x in s.split(";") if x.strip() and x.strip() != "none")
    return parse(pred_str) == parse(true_str)
```

---

## 6. Cost Estimation — Claude claude-sonnet-4-6

**Confidence: MEDIUM** — pricing numbers are from training knowledge (August 2025) and must be verified against https://www.anthropic.com/pricing before submission. Token counts are estimates based on typical image/text sizes.

### Token pricing reference (verify before use)

As of August 2025, Claude claude-sonnet-4-6 pricing:
- Input tokens: $3.00 per 1M tokens
- Output tokens: $15.00 per 1M tokens
- Image tokens: billed as input tokens; a typical JPEG at ~800x600px costs approximately 800–1200 tokens

### Per-claim cost estimate

| Component | Tokens (est.) |
|-----------|--------------|
| System prompt (~600 words) | ~800 tokens |
| Evidence rules injected per call (~300 words) | ~400 tokens |
| User history row (~100 words) | ~130 tokens |
| Claim transcript (~150 words) | ~200 tokens |
| Image × 1 (typical phone photo, resized) | ~1,000 tokens |
| Image × 2 | ~2,000 tokens |
| Image × 3 | ~3,000 tokens |
| Output (tool call JSON, ~300 tokens) | ~300 tokens |

**Average claim with 2 images:**
- Input: ~3,530 tokens
- Output: ~300 tokens
- Cost: (3,530 / 1,000,000 × $3.00) + (300 / 1,000,000 × $15.00) = **~$0.011 per claim**

**Full 44-claim run:** ~$0.48
**20-sample evaluation run:** ~$0.22

These are well within a hackathon budget at any usage tier.

### How to add token logging

```python
# anthropic SDK response includes usage metadata
print(f"Input tokens: {response.usage.input_tokens}")
print(f"Output tokens: {response.usage.output_tokens}")
```

Log these per claim and sum at the end of a run for an empirical cost report.

---

## Final Stack Summary

| Layer | Choice | Version Pin | Notes |
|-------|--------|-------------|-------|
| Language | Python | 3.11+ | f-strings, pathlib, match-case all available |
| VLM client | `anthropic` | `>=0.28,<1.0` | tool_use forced structured output |
| CSV I/O | stdlib `csv` | stdlib | DictReader / DictWriter, no pandas |
| Image encoding | stdlib `base64` + `pathlib` | stdlib | No Pillow unless resize needed |
| Evaluation | `scikit-learn` | `>=1.3.0` | classification_report, confusion_matrix |
| Env secrets | `python-dotenv` | `>=1.0.0` | `.env` file → `ANTHROPIC_API_KEY` |
| No framework | — | — | No LangChain, LiteLLM, FastAPI |

### requirements.txt (minimal)

```
anthropic>=0.28.0,<1.0
scikit-learn>=1.3.0
python-dotenv>=1.0.0
```

No other runtime dependencies are needed. The entire pipeline runs on stdlib + these three packages.

---

## Sources

- Anthropic Python SDK documentation (training knowledge, August 2025): `client.messages.create`, tool_use pattern, image block schema
- Anthropic vision docs: base64 encoding, 5MB limit, supported formats, ~1568px optimal resolution
- Anthropic pricing page: $3/$15 per 1M input/output tokens for claude-sonnet-4-6 (verify at https://www.anthropic.com/pricing)
- scikit-learn docs: `classification_report`, `confusion_matrix` API
- Python stdlib docs: `csv.DictReader`, `csv.DictWriter`, `base64.standard_b64encode`
