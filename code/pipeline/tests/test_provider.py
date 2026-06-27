"""Tests for code.pipeline.provider — factory, OllamaProvider, GeminiProvider."""

import json
from unittest.mock import MagicMock, patch

import pytest

from code.pipeline.provider import get_provider, GeminiProvider, OllamaProvider, BaseProvider

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

MINIMAL_CLAIM = {
    "user_id": "u1",
    "claim_id": "c1",
    "image_paths": "",
    "user_claim": "I dented my car",
    "claim_object": "car",
}
MINIMAL_HISTORY = {}
MINIMAL_RULES = []


def _mock_ollama_response(raw_dict: dict) -> MagicMock:
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": json.dumps(raw_dict)}
    return mock_resp


# ---------------------------------------------------------------------------
# Test group 1: Factory (get_provider)
# ---------------------------------------------------------------------------

def test_get_provider_gemini_returns_gemini_provider(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client.__init__", lambda self, **kw: None)
    p = get_provider("gemini")
    assert isinstance(p, GeminiProvider)


def test_get_provider_gemini_case_insensitive(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client.__init__", lambda self, **kw: None)
    p = get_provider("GEMINI")
    assert isinstance(p, GeminiProvider)


def test_get_provider_ollama_returns_ollama_provider():
    p = get_provider("ollama")
    assert isinstance(p, OllamaProvider)


def test_get_provider_unknown_raises_value_error():
    with pytest.raises(ValueError, match="Unknown LLM_BACKEND"):
        get_provider("anthropic")


def test_providers_implement_base_provider(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    monkeypatch.setattr("google.genai.Client.__init__", lambda self, **kw: None)
    assert isinstance(get_provider("gemini"), BaseProvider)
    assert isinstance(get_provider("ollama"), BaseProvider)


# ---------------------------------------------------------------------------
# Test group 2: OllamaProvider — request construction
# ---------------------------------------------------------------------------

_FAKE_RAW_FULL = {
    "claim_status": "supported",
    "evidence_standard_met": True,
    "evidence_standard_met_reason": "ok",
    "valid_image": True,
    "severity": "low",
    "risk_flags": [],
    "issue_type": "dent",
    "object_part": "door",
    "claim_status_justification": "ok",
    "supporting_image_ids": [],
}


def test_ollama_provider_posts_to_correct_endpoint():
    p = OllamaProvider(base_url="http://localhost:11434", model="llama3")
    with patch("httpx.post", return_value=_mock_ollama_response(_FAKE_RAW_FULL)) as mock_post:
        p.generate(MINIMAL_CLAIM, MINIMAL_HISTORY, MINIMAL_RULES)
    mock_post.assert_called_once()
    call_args = mock_post.call_args
    assert "http://localhost:11434/api/generate" in str(call_args)


def test_ollama_provider_uses_env_vars(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://custom-host:9999")
    monkeypatch.setenv("OLLAMA_MODEL", "mistral")
    p = OllamaProvider()
    assert p._base_url == "http://custom-host:9999"
    assert p._model == "mistral"


def test_ollama_provider_default_model(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    p = OllamaProvider()
    assert p._model == "llama3"


def test_ollama_provider_sends_model_in_payload():
    p = OllamaProvider(base_url="http://localhost:11434", model="mistral")
    fake_raw = {
        "claim_status": "not_enough_information",
        "evidence_standard_met": False,
        "evidence_standard_met_reason": "",
        "valid_image": False,
        "severity": "unknown",
        "risk_flags": [],
        "issue_type": "unknown",
        "object_part": "",
        "claim_status_justification": "",
        "supporting_image_ids": [],
    }
    with patch("httpx.post", return_value=_mock_ollama_response(fake_raw)) as mock_post:
        p.generate(MINIMAL_CLAIM, MINIMAL_HISTORY, MINIMAL_RULES)
    payload = mock_post.call_args.kwargs.get("json") or mock_post.call_args[1].get("json", {})
    assert payload["model"] == "mistral"


def test_ollama_provider_returns_5_tuple_on_success():
    p = OllamaProvider()
    fake_raw = {
        "claim_status": "supported",
        "evidence_standard_met": True,
        "evidence_standard_met_reason": "ok",
        "valid_image": True,
        "severity": "medium",
        "risk_flags": [],
        "issue_type": "scratch",
        "object_part": "bumper",
        "claim_status_justification": "visible",
        "supporting_image_ids": ["img_1"],
    }
    with patch("httpx.post", return_value=_mock_ollama_response(fake_raw)):
        raw_dict, latency_ms, error, in_tok, out_tok = p.generate(
            MINIMAL_CLAIM, MINIMAL_HISTORY, MINIMAL_RULES
        )
    assert raw_dict is not None
    assert error is None
    assert isinstance(latency_ms, int)
    assert in_tok == 0 and out_tok == 0


def test_ollama_provider_returns_error_tuple_on_http_failure():
    p = OllamaProvider()
    with patch("httpx.post", side_effect=Exception("connection refused")):
        raw_dict, latency_ms, error, in_tok, out_tok = p.generate(
            MINIMAL_CLAIM, MINIMAL_HISTORY, MINIMAL_RULES
        )
    assert raw_dict is None
    assert "connection refused" in error
    assert latency_ms == 0


# ---------------------------------------------------------------------------
# Test group 3: GeminiProvider — passthrough
# ---------------------------------------------------------------------------

def test_gemini_provider_generate_returns_5_tuple(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")

    fake_verdict_dict = {
        "claim_status": "supported",
        "evidence_standard_met": True,
        "evidence_standard_met_reason": "ok",
        "valid_image": True,
        "severity": "low",
        "risk_flags": [],
        "issue_type": "dent",
        "object_part": "door",
        "claim_status_justification": "ok",
        "supporting_image_ids": ["img_1"],
    }

    mock_response = MagicMock()
    mock_response.parsed = MagicMock()
    mock_response.parsed.model_dump.return_value = fake_verdict_dict
    mock_response.usage_metadata.prompt_token_count = 100
    mock_response.usage_metadata.candidates_token_count = 50

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("google.genai.Client", return_value=mock_client):
        from code.pipeline.provider import GeminiProvider as GP
        p = GP(api_key="fake-key")
        p._client = mock_client
        result = p.generate(MINIMAL_CLAIM, MINIMAL_HISTORY, MINIMAL_RULES)

    raw_dict, latency_ms, error, in_tok, out_tok = result
    assert raw_dict == fake_verdict_dict
    assert error is None
    assert in_tok == 100
    assert out_tok == 50
