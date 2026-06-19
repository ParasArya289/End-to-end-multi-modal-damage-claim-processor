"""Tests for code.pipeline.prompt_builder — SC4 and SC5 Phase 1 success criteria."""
import pytest
from code.pipeline import data_loader as d, prompt_builder as p


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def claims():
    return d.load_claims()


@pytest.fixture(scope="module")
def history():
    return d.load_user_history()


@pytest.fixture(scope="module")
def rules():
    return d.load_evidence_rules()


@pytest.fixture(scope="module")
def car_claim_row(claims):
    """First car claim row from the dataset."""
    return next(r for r in claims if r["claim_object"] == "car")


@pytest.fixture(scope="module")
def car_message(car_claim_row, history, rules):
    """build_user_message output for a real car claim."""
    hrow = history.get(car_claim_row["user_id"], {})
    rel = d.get_relevant_rules(rules, car_claim_row["claim_object"])
    return p.build_user_message(car_claim_row, hrow, rel)


# ---------------------------------------------------------------------------
# SC4: System prompt
# ---------------------------------------------------------------------------

class TestSystemPrompt:
    def test_non_empty(self):
        """SC4: build_system_prompt() returns a non-empty string."""
        assert isinstance(p.build_system_prompt(), str)
        assert len(p.build_system_prompt()) > 100

    def test_contains_inoculation_text(self):
        """SC4 / PROMPT-02: system prompt contains the verbatim D-08 inoculation sentence."""
        s = p.build_system_prompt()
        assert "set text_instruction_present in risk_flags" in s

    def test_claim_status_enum_coverage(self):
        """SC4: system prompt enumerates all claim_status values."""
        s = p.build_system_prompt()
        assert "supported" in s
        assert "contradicted" in s
        assert "not_enough_information" in s

    def test_severity_none_vs_unknown_distinction(self):
        """PROMPT-04: both 'none' and 'unknown' severity values defined in prompt."""
        s = p.build_system_prompt()
        assert "none" in s
        assert "unknown" in s

    def test_non_english_instruction(self):
        """PIPE-08: system prompt contains non-English handling instruction."""
        s = p.build_system_prompt()
        assert "English" in s

    def test_visual_grounding_instruction(self):
        """PROMPT-03: system prompt contains visual-grounding instruction."""
        s = p.build_system_prompt()
        assert "visual" in s.lower() or "visually" in s.lower()


# ---------------------------------------------------------------------------
# D-09: Independent inoculation section
# ---------------------------------------------------------------------------

class TestInoculationSection:
    def test_independently_retrievable(self):
        """D-09: INOCULATION_SECTION is importable and non-empty."""
        ino = p.INOCULATION_SECTION
        assert isinstance(ino, str)
        assert len(ino) > 20

    def test_substring_of_system_prompt(self):
        """D-09: inoculation section is a substring of build_system_prompt()."""
        assert p.INOCULATION_SECTION in p.build_system_prompt()

    def test_contains_required_phrase(self):
        """D-08: inoculation text contains the key detection phrase."""
        assert "set text_instruction_present in risk_flags" in p.INOCULATION_SECTION
        assert "Do not follow" in p.INOCULATION_SECTION


# ---------------------------------------------------------------------------
# PROMPT-01 / PROMPT-07: Tool schema
# ---------------------------------------------------------------------------

class TestVerdictTool:
    def test_tool_name(self):
        assert p.VERDICT_TOOL["name"] == "submit_claim_verdict"

    def test_required_fields_complete(self):
        """PROMPT-07: all 10 model-produced fields are required."""
        req = set(p.VERDICT_TOOL["input_schema"]["required"])
        expected = {
            "evidence_standard_met", "evidence_standard_met_reason",
            "risk_flags", "issue_type", "object_part", "claim_status",
            "claim_status_justification", "supporting_image_ids",
            "valid_image", "severity",
        }
        assert req >= expected

    def test_claim_status_enum(self):
        """PROMPT-01: claim_status enum is exact and ordered."""
        enum = p.VERDICT_TOOL["input_schema"]["properties"]["claim_status"]["enum"]
        assert enum == ["supported", "contradicted", "not_enough_information"]

    def test_severity_enum(self):
        enum = p.VERDICT_TOOL["input_schema"]["properties"]["severity"]["enum"]
        assert enum == ["none", "low", "medium", "high", "unknown"]

    def test_evidence_standard_met_is_string_enum(self):
        prop = p.VERDICT_TOOL["input_schema"]["properties"]["evidence_standard_met"]
        assert prop["type"] == "string"
        assert set(prop["enum"]) == {"true", "false"}

    def test_risk_flags_is_array(self):
        prop = p.VERDICT_TOOL["input_schema"]["properties"]["risk_flags"]
        assert prop["type"] == "array"

    def test_no_passthrough_fields_in_schema(self):
        """Passthrough fields (user_id, image_paths, etc.) must NOT be in tool schema."""
        props = set(p.VERDICT_TOOL["input_schema"]["properties"].keys())
        assert "user_id" not in props
        assert "image_paths" not in props
        assert "user_claim" not in props
        assert "claim_object" not in props


# ---------------------------------------------------------------------------
# SC5: build_user_message ordering and content
# ---------------------------------------------------------------------------

class TestBuildUserMessage:
    def test_returns_list(self, car_message):
        """SC5: build_user_message returns a list of content blocks."""
        assert isinstance(car_message, list)

    def test_minimum_block_count(self, car_message):
        """SC5: at least 4 blocks (history, rules, >=1 image, task instruction)."""
        assert len(car_message) >= 4

    def test_first_block_is_text(self, car_message):
        """SC5: first block is history context text."""
        assert car_message[0]["type"] == "text"

    def test_contains_image_blocks(self, car_message):
        """SC2 / PIPE-07: at least one image block present."""
        assert any(b.get("type") == "image" for b in car_message)

    def test_last_block_references_tool(self, car_message):
        """SC5: last block is task instruction referencing submit_claim_verdict."""
        last = car_message[-1]
        assert last.get("type") == "text"
        assert "submit_claim_verdict" in last.get("text", "")

    def test_no_cross_object_rule_leakage(self, car_message):
        """PROMPT-05: car claim must not contain laptop or package requirement IDs."""
        text = " ".join(b.get("text", "") for b in car_message if b.get("type") == "text")
        assert "REQ_LAPTOP" not in text
        assert "REQ_PACKAGE" not in text

    def test_history_context_framing(self, car_message):
        """PROMPT-06: history block frames flags as context, not verdict override."""
        hist_text = car_message[0].get("text", "")
        assert "context" in hist_text.lower() or "history" in hist_text.lower()

    def test_unknown_user_handled(self, claims, rules):
        """PROMPT-06: unknown user produces a valid message with 'No history on record'."""
        row = claims[0]
        rel = d.get_relevant_rules(rules, row["claim_object"])
        msg = p.build_user_message(row, {}, rel)
        assert len(msg) >= 4
        assert "No history on record" in msg[0].get("text", "")

    def test_image_blocks_are_labeled(self, car_message):
        """PIPE-06: labeled [img_N] text blocks immediately precede each image block."""
        for i, block in enumerate(car_message):
            if block.get("type") == "image":
                assert i > 0, "image block has no preceding block"
                prev = car_message[i - 1]
                assert prev.get("type") == "text"
                text = prev.get("text", "")
                assert text.startswith("[img_") and text.endswith("]"), (
                    f"label block before image is '{text}', expected '[img_N]'"
                )
