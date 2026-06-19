"""
Tests for code/pipeline/risk_flags.py — two-layer risk flag logic.

Tests run against real dataset/user_history.csv (no fixtures dir per D-06).
No API calls anywhere in this test file (D-07).
"""

import sys
from pathlib import Path

# Ensure repo root is on sys.path so `code.pipeline` is importable.
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest
from code.pipeline import data_loader as d
from code.pipeline import risk_flags as r


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def history():
    """Real user history dict from dataset/user_history.csv."""
    return d.load_user_history()


# ---------------------------------------------------------------------------
# Task 1: Module constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_history_flags_contains_user_history_risk(self):
        assert "user_history_risk" in r.HISTORY_FLAGS

    def test_history_flags_contains_manual_review_required(self):
        assert "manual_review_required" in r.HISTORY_FLAGS

    def test_history_flags_has_exactly_two_members(self):
        assert len(r.HISTORY_FLAGS) == 2

    def test_vlm_flags_contains_text_instruction_present(self):
        """RISK-04: text_instruction_present must be in the VLM vocabulary."""
        assert "text_instruction_present" in r.VLM_FLAGS

    def test_vlm_flags_contains_expected_image_flags(self):
        expected = {
            "blurry_image",
            "cropped_or_obstructed",
            "low_light_or_glare",
            "wrong_angle",
            "wrong_object",
            "wrong_object_part",
            "damage_not_visible",
            "claim_mismatch",
            "possible_manipulation",
            "non_original_image",
            "text_instruction_present",
        }
        for flag in expected:
            assert flag in r.VLM_FLAGS, f"Missing VLM flag: {flag}"

    def test_vlm_flags_no_history_flags_leak(self):
        """History-layer flags must not appear in VLM vocabulary."""
        for hf in r.HISTORY_FLAGS:
            assert hf not in r.VLM_FLAGS, f"History flag leaked into VLM_FLAGS: {hf}"

    def test_no_anthropic_import(self):
        """risk_flags.py must not import anthropic (no network calls)."""
        import code.pipeline.risk_flags as module
        import importlib
        # Check module source does not import anthropic
        source_path = Path(module.__file__)
        content = source_path.read_text()
        assert "import anthropic" not in content


# ---------------------------------------------------------------------------
# Task 1: get_history_risk_flags
# ---------------------------------------------------------------------------

class TestGetHistoryRiskFlags:
    def test_user_013_both_flags(self, history):
        """user_013 has 'user_history_risk;manual_review_required' — both returned in order."""
        result = r.get_history_risk_flags("user_013", history)
        assert result == ["user_history_risk", "manual_review_required"]

    def test_user_005_single_flag(self, history):
        """user_005 has 'user_history_risk' — single flag returned."""
        result = r.get_history_risk_flags("user_005", history)
        assert result == ["user_history_risk"]

    def test_user_001_none_returns_empty(self, history):
        """user_001 has 'none' — returns empty list."""
        result = r.get_history_risk_flags("user_001", history)
        assert result == []

    def test_unknown_user_returns_empty(self, history):
        """Unknown user_id must not crash; returns empty list."""
        result = r.get_history_risk_flags("nope", history)
        assert result == []

    def test_only_history_flags_returned(self, history):
        """Result must only contain HISTORY_FLAGS members — no VLM flags."""
        for user_id in ["user_013", "user_005", "user_016"]:
            flags = r.get_history_risk_flags(user_id, history)
            for flag in flags:
                assert flag in r.HISTORY_FLAGS, (
                    f"Non-history flag '{flag}' returned for {user_id}"
                )

    def test_order_user_history_risk_before_manual_review(self, history):
        """user_history_risk must always precede manual_review_required."""
        for user_id in list(history.keys()):
            flags = r.get_history_risk_flags(user_id, history)
            if "user_history_risk" in flags and "manual_review_required" in flags:
                assert flags.index("user_history_risk") < flags.index("manual_review_required"), (
                    f"Order violation for {user_id}: {flags}"
                )

    def test_manual_review_only_user(self, history):
        """user_032 has only manual_review_required — returns ['manual_review_required']."""
        result = r.get_history_risk_flags("user_032", history)
        assert result == ["manual_review_required"]


# ---------------------------------------------------------------------------
# Task 2: merge_risk_flags
# ---------------------------------------------------------------------------

class TestMergeRiskFlags:
    def test_vlm_and_history_combined(self):
        """History flags appear after VLM flags."""
        result = r.merge_risk_flags(
            ["wrong_object", "claim_mismatch"],
            ["manual_review_required"]
        )
        assert result == "wrong_object;claim_mismatch;manual_review_required"

    def test_empty_both_returns_none(self):
        """No flags at all — must return literal 'none', not ''."""
        assert r.merge_risk_flags([], []) == "none"

    def test_none_sentinel_in_vlm_returns_none(self):
        """['none'] VLM input with no history should return 'none'."""
        assert r.merge_risk_flags(["none"], []) == "none"

    def test_none_sentinel_filtered_when_real_flags_present(self):
        """'none' sentinel mixed with real flags should not appear in output."""
        result = r.merge_risk_flags(["blurry_image", "none"], [])
        assert result == "blurry_image"
        assert "none" not in result.split(";")

    def test_single_vlm_flag(self):
        result = r.merge_risk_flags(["blurry_image"], ["user_history_risk"])
        assert result == "blurry_image;user_history_risk"

    def test_duplicate_across_layers_deduped(self):
        """A flag appearing in both layers should appear only once."""
        result = r.merge_risk_flags(["user_history_risk"], ["user_history_risk"])
        assert result == "user_history_risk"

    def test_empty_string_items_filtered(self):
        """Empty strings in inputs should not produce stray semicolons."""
        result = r.merge_risk_flags(["", "blurry_image"], [""])
        assert result == "blurry_image"

    def test_vlm_flags_order_preserved(self):
        """Order within vlm_flags must be preserved (not sorted)."""
        result = r.merge_risk_flags(["claim_mismatch", "blurry_image"], [])
        assert result == "claim_mismatch;blurry_image"

    def test_history_flags_order_preserved(self):
        """History flags order preserved as passed in."""
        result = r.merge_risk_flags([], ["user_history_risk", "manual_review_required"])
        assert result == "user_history_risk;manual_review_required"

    def test_no_trailing_or_leading_semicolons(self):
        """Result must not start or end with semicolon."""
        for combo in [
            (["blurry_image"], []),
            ([], ["user_history_risk"]),
            (["wrong_object"], ["manual_review_required"]),
        ]:
            result = r.merge_risk_flags(*combo)
            assert not result.startswith(";")
            assert not result.endswith(";")
