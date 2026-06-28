"""
code.pipeline.provider — LLM backend abstraction.

Exports:
  get_provider(backend: str) -> BaseProvider
  BaseProvider (ABC)
  GeminiProvider
  OllamaProvider
"""

import json as _json
import os
import time
from abc import ABC, abstractmethod

from google import genai
from google.genai import types as genai_types
from google.genai import errors as genai_errors
import httpx

from code.pipeline.prompt_builder import build_system_prompt, build_user_message, ClaimVerdict
from code.pipeline.image_encoder import build_gemini_image_parts, build_image_blocks

MODEL = "gemini-2.0-flash"
MAX_TOKENS = 1024
RETRY_DELAYS = [1, 2, 4]
TRANSIENT_ERRORS = (
    genai_errors.ClientError,
    genai_errors.ServerError,
    httpx.TimeoutException,
    httpx.ConnectError,
)


class BaseProvider(ABC):
    @abstractmethod
    def generate(
        self,
        claim_row: dict,
        history_row: dict,
        relevant_rules: list,
    ) -> tuple:
        """Return 5-tuple: (raw_dict|None, latency_ms, error|None, input_tokens, output_tokens)"""
        ...


class GeminiProvider(BaseProvider):
    def __init__(self, api_key: str | None = None):
        self._client = genai.Client(api_key=api_key or os.environ["GOOGLE_API_KEY"])

    def generate(self, claim_row: dict, history_row: dict, relevant_rules: list) -> tuple:
        last_exc = None
        for attempt, delay in enumerate(RETRY_DELAYS):
            start = time.monotonic()
            try:
                image_parts = build_gemini_image_parts(claim_row.get("image_paths", ""))
                text_blocks = [b for b in build_user_message(claim_row, history_row, relevant_rules)
                               if b.get("type") == "text"]
                text_parts = [genai_types.Part.from_text(text=b["text"]) for b in text_blocks]
                leading_parts = text_parts[:-1]
                tail_part = text_parts[-1]
                contents = leading_parts + image_parts + [tail_part]

                response = self._client.models.generate_content(
                    model=MODEL,
                    contents=contents,
                    config=genai_types.GenerateContentConfig(
                        system_instruction=build_system_prompt(),
                        response_mime_type="application/json",
                        response_schema=ClaimVerdict,
                        max_output_tokens=MAX_TOKENS,
                    ),
                )
                latency_ms = int((time.monotonic() - start) * 1000)
                if response.parsed is None:
                    raise ValueError(f"Gemini returned no parsed output. text={response.text!r}")
                raw_dict = response.parsed.model_dump()
                input_tokens = response.usage_metadata.prompt_token_count or 0
                output_tokens = response.usage_metadata.candidates_token_count or 0
                return (raw_dict, latency_ms, None, input_tokens, output_tokens)

            except genai_errors.ClientError as exc:
                if exc.code in (400, 403):
                    raise
                last_exc = exc
                if attempt < len(RETRY_DELAYS) - 1:
                    time.sleep(delay)
            except (genai_errors.ServerError, httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt < len(RETRY_DELAYS) - 1:
                    time.sleep(delay)
            except ValueError:
                raise

        return (None, 0, str(last_exc), 0, 0)


class OllamaProvider(BaseProvider):
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
    ):
        self._base_url = (base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self._model = model or os.environ.get("OLLAMA_MODEL", "llama3")

    # Required fields gemma4 must include — appended to system prompt so
    # format:json mode returns the full schema, not a partial subset.
    _OLLAMA_SCHEMA_INSTRUCTION = (
        "\n\nYou MUST respond with a JSON object containing ALL of these fields:\n"
        "- claim_status: one of supported, contradicted, not_enough_information\n"
        "- evidence_standard_met: true or false\n"
        "- evidence_standard_met_reason: short sentence explaining the evidence decision\n"
        "- risk_flags: list of applicable flags (e.g. [\"damage_not_visible\"])\n"
        "- issue_type: e.g. dent, scratch, crack, glass_shatter, broken_part, "
        "missing_part, torn_packaging, crushed_packaging, water_damage, stain, none, or unknown\n"
        "- object_part: specific part claimed (e.g. front_bumper, rear_bumper, door, hood, "
        "windshield, side_mirror, headlight, taillight, screen, keyboard, trackpad, hinge, "
        "lid, box, seal, label — use unknown only if truly indeterminate)\n"
        "- claim_status_justification: one or two sentences grounded in what is visually present\n"
        "- supporting_image_ids: list of image IDs that support the decision (e.g. [\"img_1\"])\n"
        "- valid_image: true if the image set is usable for review, otherwise false\n"
        "- severity: none, low, medium, high, or unknown\n"
        "Do not omit any field. Do not call any tool or function."
    )

    def generate(self, claim_row: dict, history_row: dict, relevant_rules: list) -> tuple:
        system_prompt = build_system_prompt() + self._OLLAMA_SCHEMA_INSTRUCTION
        text_blocks = [b for b in build_user_message(claim_row, history_row, relevant_rules)
                       if b.get("type") == "text"]
        user_text = "\n".join(b["text"] for b in text_blocks)

        # Collect base64 image data for multimodal models (Ollama images field).
        # Images may be AVIF despite .jpg extension — convert to PNG via Pillow.
        images = []
        try:
            import base64 as _b64
            import io
            from PIL import Image as _PILImage
            from code.pipeline.image_encoder import _resolve_path, _DEFAULT_DATASET_DIR
            raw_paths = claim_row.get("image_paths", "")
            path_list = [p.strip() for p in raw_paths.split(";") if p.strip()] if raw_paths else []
            for p in path_list:
                resolved = _resolve_path(p, _DEFAULT_DATASET_DIR)
                if not resolved.exists():
                    continue
                buf = io.BytesIO()
                with _PILImage.open(resolved) as img:
                    img.convert("RGB").save(buf, format="PNG")
                images.append(_b64.b64encode(buf.getvalue()).decode("utf-8"))
        except Exception:
            pass

        # Use /api/chat for multimodal support; images go in the user message.
        # Fall back to /api/generate (text-only) when no images are present.
        start = time.monotonic()
        try:
            if images:
                payload = {
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_text, "images": images},
                    ],
                    "stream": False,
                    "format": "json",
                }
                resp = httpx.post(
                    f"{self._base_url}/api/chat",
                    json=payload,
                    timeout=120.0,
                )
                resp.raise_for_status()
                latency_ms = int((time.monotonic() - start) * 1000)
                body = resp.json()
                raw_text = body.get("message", {}).get("content", "")
            else:
                payload = {
                    "model": self._model,
                    "system": system_prompt,
                    "prompt": user_text,
                    "stream": False,
                    "format": "json",
                }
                resp = httpx.post(
                    f"{self._base_url}/api/generate",
                    json=payload,
                    timeout=120.0,
                )
                resp.raise_for_status()
                latency_ms = int((time.monotonic() - start) * 1000)
                body = resp.json()
                raw_text = body.get("response", "")
            raw_dict = _json.loads(raw_text)
            # Ollama may wrap output in {"tool_name": ..., "params": {...}} — unwrap it
            if "params" in raw_dict and "claim_status" not in raw_dict:
                raw_dict = raw_dict["params"]
            return (raw_dict, latency_ms, None, 0, 0)
        except Exception as exc:
            return (None, 0, str(exc), 0, 0)


def get_provider(backend: str) -> BaseProvider:
    """Return the provider for the given backend name.

    Args:
        backend: 'gemini' or 'ollama' (case-insensitive).

    Raises:
        ValueError: If backend is not recognized.
    """
    b = backend.strip().lower()
    if b == "gemini":
        return GeminiProvider()
    if b == "ollama":
        return OllamaProvider()
    raise ValueError(f"Unknown LLM_BACKEND '{backend}'. Choose 'gemini' or 'ollama'.")
