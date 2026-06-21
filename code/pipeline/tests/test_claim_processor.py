"""
Tests for code.main helper functions — normalization and output row assembly.

Guards against silent regressions in the pure helper functions that cannot be
exercised during a live API run:
  - coerce_bool: D-04 bool/int/string normalization
  - coerce_enum: D-05 enum coercion and custom fallback
  - make_sentinel_row: D-02 exhausted-retry safe defaults
  - count_existing_rows: D-11 auto-resume counting (absent/empty/partial/mismatch)
  - normalize_verdict: D-04/D-05/D-06 combined VLM response normalization

See decisions in .planning/phases/02-claim-processor-output-csv/02-CONTEXT.md
and pitfalls in .planning/phases/02-claim-processor-output-csv/02-RESEARCH.md
"""
import csv
import pytest
from pathlib import Path

from code.main import (
    coerce_bool,
    coerce_enum,
    normalize_verdict,
    make_sentinel_row,
    count_existing_rows,
)
from code.pipeline.data_loader import OUTPUT_COLUMNS
from code.pipeline.risk_flags import VLM_FLAGS


# ---------------------------------------------------------------------------
# Shared test fixture: minimal valid raw_verdict dict
# Each TestNormalizeVerdict test overrides only the field under test.
# ---------------------------------------------------------------------------

def _make_raw(**overrides) -> dict:
    """Build a minimal valid raw verdict dict for normalize_verdict tests.

    All required fields are present with valid defaults.  Override specific
    fields by passing keyword arguments.
    """
    base = {
        "evidence_standard_met": True,
        "evidence_standard_met_reason": "Clear damage visible on front bumper",
        "risk_flags": [],
        "issue_type": "dent",
        "object_part": "front bumper",
        "claim_status": "supported",
        "claim_status_justification": "Image clearly shows the reported dent",
        "supporting_image_ids": ["img_1"],
        "valid_image": True,
        "severity": "medium",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# TestCoerceBool
# ---------------------------------------------------------------------------

class TestCoerceBool:
    """Guards D-04: bool coercion — Python bool/int/string variants -> 'true'/'false'."""

    def test_python_bool_true(self):
        """Guards D-04: Python True (not the string) normalizes to 'true'."""
        assert coerce_bool(True) == "true"

    def test_python_bool_false(self):
        """Guards D-04: Python False (not the string) normalizes to 'false'."""
        assert coerce_bool(False) == "false"

    def test_int_truthy(self):
        """Guards D-04: integer 1 (non-zero) normalizes to 'true'."""
        assert coerce_bool(1) == "true"

    def test_int_falsy(self):
        """Guards D-04: integer 0 normalizes to 'false'."""
        assert coerce_bool(0) == "false"

    def test_string_True(self):
        """Guards D-04: string 'True' (mixed case) normalizes to 'true'."""
        assert coerce_bool("True") == "true"

    def test_string_true_lower(self):
        """Guards D-04: string 'true' (all lower) normalizes to 'true'."""
        assert coerce_bool("true") == "true"

    def test_string_TRUE_upper(self):
        """Guards D-04: string 'TRUE' (all upper) normalizes to 'true'."""
        assert coerce_bool("TRUE") == "true"

    def test_string_one(self):
        """Guards D-04: string '1' normalizes to 'true'."""
        assert coerce_bool("1") == "true"

    def test_string_False(self):
        """Guards D-04: string 'False' (mixed case) normalizes to 'false'."""
        assert coerce_bool("False") == "false"

    def test_string_FALSE(self):
        """Guards D-04: string 'FALSE' (all upper) normalizes to 'false'."""
        assert coerce_bool("FALSE") == "false"

    def test_string_zero(self):
        """Guards D-04: string '0' normalizes to 'false'."""
        assert coerce_bool("0") == "false"

    def test_string_random(self):
        """Guards D-04: any unrecognized string normalizes to 'false' (conservative)."""
        assert coerce_bool("random_value") == "false"


# ---------------------------------------------------------------------------
# TestCoerceEnum
# ---------------------------------------------------------------------------

class TestCoerceEnum:
    """Guards D-05: enum coercion — valid/invalid/custom-fallback behavior."""

    def test_valid_value(self):
        """Guards D-05: a value in the allowed set is returned as-is (lowercased)."""
        assert coerce_enum("dent", {"dent", "scratch"}) == "dent"

    def test_valid_value_uppercase(self):
        """Guards D-05: case-insensitive matching — 'DENT' -> 'dent'."""
        assert coerce_enum("DENT", {"dent", "scratch"}) == "dent"

    def test_invalid_value_returns_unknown(self):
        """Guards D-05: a value not in the allowed set returns the default 'unknown'."""
        assert coerce_enum("flood", {"dent", "scratch"}) == "unknown"

    def test_custom_fallback(self):
        """Guards D-05: caller-supplied fallback is returned when value is invalid."""
        assert coerce_enum("bogus", {"a", "b"}, fallback="none") == "none"

    def test_claim_status_valid(self):
        """Guards OUT-04: valid claim_status passes through enum coercion unchanged."""
        allowed = {"supported", "contradicted", "not_enough_information"}
        assert coerce_enum("supported", allowed) == "supported"

    def test_claim_status_invalid(self):
        """Guards OUT-04: invalid claim_status falls back to 'not_enough_information'."""
        allowed = {"supported", "contradicted", "not_enough_information"}
        result = coerce_enum("approved", allowed, fallback="not_enough_information")
        assert result == "not_enough_information"


# ---------------------------------------------------------------------------
# TestMakeSentinelRow
# ---------------------------------------------------------------------------

class TestMakeSentinelRow:
    """Guards D-02: sentinel row — safe defaults for exhausted-retry claims."""

    @pytest.fixture
    def sentinel(self):
        """Return a sentinel row with 'timeout' as the error message."""
        return make_sentinel_row("timeout")

    def test_claim_status_value(self, sentinel):
        """Guards D-02: sentinel claim_status is 'not_enough_information'."""
        assert sentinel["claim_status"] == "not_enough_information"

    def test_evidence_standard_met_false(self, sentinel):
        """Guards D-02: sentinel evidence_standard_met is 'false' (conservative)."""
        assert sentinel["evidence_standard_met"] == "false"

    def test_valid_image_false(self, sentinel):
        """Guards D-02: sentinel valid_image is 'false' (conservative)."""
        assert sentinel["valid_image"] == "false"

    def test_severity_unknown(self, sentinel):
        """Guards D-02: sentinel severity is 'unknown' (no evidence to assess)."""
        assert sentinel["severity"] == "unknown"

    def test_risk_flags_none(self, sentinel):
        """Guards D-02: sentinel risk_flags is the literal string 'none'."""
        assert sentinel["risk_flags"] == "none"

    def test_supporting_image_ids_none(self, sentinel):
        """Guards D-02: sentinel supporting_image_ids is the literal string 'none'."""
        assert sentinel["supporting_image_ids"] == "none"

    def test_error_in_reason(self, sentinel):
        """Guards D-02: error message is embedded in evidence_standard_met_reason."""
        assert "timeout" in sentinel["evidence_standard_met_reason"]

    def test_error_in_justification(self, sentinel):
        """Guards D-02: error message is embedded in claim_status_justification."""
        assert "timeout" in sentinel["claim_status_justification"]


# ---------------------------------------------------------------------------
# TestCountExistingRows
# ---------------------------------------------------------------------------

class TestCountExistingRows:
    """Guards D-11: auto-resume counting — all five file states handled correctly."""

    def _write_csv(self, path: Path, rows: list[list]) -> None:
        """Write rows as raw CSV text to path. First row is treated as header."""
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for row in rows:
                writer.writerow(row)

    def test_absent_file(self, tmp_path):
        """Guards D-11: absent file returns 0 (safe start)."""
        assert count_existing_rows(tmp_path / "nonexistent.csv") == 0

    def test_empty_file(self, tmp_path):
        """Guards D-11: empty file (zero bytes) returns 0."""
        p = tmp_path / "output.csv"
        p.write_text("", encoding="utf-8")
        assert count_existing_rows(p) == 0

    def test_header_only(self, tmp_path):
        """Guards D-11: file with only header row returns 0 data rows."""
        p = tmp_path / "output.csv"
        self._write_csv(p, [OUTPUT_COLUMNS])
        assert count_existing_rows(p) == 0

    def test_five_rows(self, tmp_path):
        """Guards D-11: file with header + 5 data rows returns 5."""
        p = tmp_path / "output.csv"
        data_row = ["v"] * len(OUTPUT_COLUMNS)
        self._write_csv(p, [OUTPUT_COLUMNS] + [data_row] * 5)
        assert count_existing_rows(p) == 5

    def test_header_mismatch_returns_zero(self, tmp_path):
        """Guards D-11 + Pitfall 2: mismatched header triggers warning and returns 0.

        When output.csv was written with wrong columns, auto-resume should reset
        (return 0) so main() overwrites the file with the correct schema.
        """
        p = tmp_path / "output.csv"
        self._write_csv(p, [["col_a", "col_b"], ["v1", "v2"]])
        assert count_existing_rows(p) == 0


# ---------------------------------------------------------------------------
# TestNormalizeVerdict
# ---------------------------------------------------------------------------

class TestNormalizeVerdict:
    """Guards D-04/D-05/D-06 combined: VLM response normalization."""

    def test_bool_coercion_in_evidence_standard_met(self):
        """Guards D-04: Python True in evidence_standard_met -> 'true' string."""
        raw = _make_raw(evidence_standard_met=True)
        result = normalize_verdict(raw, history_flags=[])
        assert result["evidence_standard_met"] == "true"

    def test_bool_coercion_in_valid_image(self):
        """Guards D-04: string 'False' in valid_image -> 'false' string."""
        raw = _make_raw(valid_image="False")
        result = normalize_verdict(raw, history_flags=[])
        assert result["valid_image"] == "false"

    def test_vlm_flag_hallucination_filtered(self):
        """Guards D-06: flags not in VLM_FLAGS vocabulary are stripped from output.

        The VLM may hallucinate flag names outside the 11-flag closed vocabulary.
        Only VLM_FLAGS members survive the filter.
        """
        raw = _make_raw(risk_flags=["blurry_image", "hallucinated_xyz"])
        result = normalize_verdict(raw, history_flags=[])
        assert "hallucinated_xyz" not in result["risk_flags"]

    def test_vlm_flag_valid_passes_through(self):
        """Guards D-06: valid VLM flags within the vocabulary are preserved."""
        raw = _make_raw(risk_flags=["blurry_image"])
        result = normalize_verdict(raw, history_flags=[])
        assert "blurry_image" in result["risk_flags"]

    def test_history_flags_appended(self):
        """Guards D-06 + RISK-03: history flags appear after VLM flags in merged output."""
        raw = _make_raw(risk_flags=[])
        result = normalize_verdict(raw, history_flags=["user_history_risk"])
        assert "user_history_risk" in result["risk_flags"]

    def test_history_flags_order_after_vlm_flags(self):
        """Guards RISK-03: VLM flags appear before history flags in the merged string."""
        raw = _make_raw(risk_flags=["blurry_image"])
        result = normalize_verdict(raw, history_flags=["user_history_risk"])
        flags = result["risk_flags"].split(";")
        assert flags.index("blurry_image") < flags.index("user_history_risk")

    def test_object_part_free_text_passthrough(self):
        """Guards Pitfall 4: object_part with plausible free-text value passes through.

        D-05 maps non-enum values to 'unknown' for issue_type, but object_part
        has no closed enum — free-text values like 'front bumper' must pass through.
        """
        raw = _make_raw(object_part="front bumper")
        result = normalize_verdict(raw, history_flags=[])
        assert result["object_part"] == "front bumper"

    def test_object_part_empty_becomes_unknown(self):
        """Guards Pitfall 4: empty string object_part -> 'unknown'."""
        raw = _make_raw(object_part="")
        result = normalize_verdict(raw, history_flags=[])
        assert result["object_part"] == "unknown"

    def test_object_part_none_becomes_unknown(self):
        """Guards Pitfall 4: None object_part -> 'unknown'."""
        raw = _make_raw(object_part=None)
        result = normalize_verdict(raw, history_flags=[])
        assert result["object_part"] == "unknown"

    def test_supporting_image_ids_joined(self):
        """Guards OUT-03: list of image IDs is joined with semicolon."""
        raw = _make_raw(supporting_image_ids=["img_1", "img_2"])
        result = normalize_verdict(raw, history_flags=[])
        assert result["supporting_image_ids"] == "img_1;img_2"

    def test_supporting_image_ids_empty_becomes_none(self):
        """Guards OUT-03: empty list of image IDs -> literal string 'none'."""
        raw = _make_raw(supporting_image_ids=[])
        result = normalize_verdict(raw, history_flags=[])
        assert result["supporting_image_ids"] == "none"

    def test_issue_type_invalid_becomes_unknown(self):
        """Guards D-05 + OUT-05: issue_type not in allowed enum -> 'unknown'."""
        raw = _make_raw(issue_type="flood")
        result = normalize_verdict(raw, history_flags=[])
        assert result["issue_type"] == "unknown"

    def test_severity_invalid_becomes_unknown(self):
        """Guards D-05 + OUT-07: severity not in allowed enum -> 'unknown'."""
        raw = _make_raw(severity="catastrophic")
        result = normalize_verdict(raw, history_flags=[])
        assert result["severity"] == "unknown"

    def test_all_vlm_flags_in_vocabulary_pass(self):
        """Guards D-06: every member of VLM_FLAGS is preserved after filtering."""
        all_vlm = list(VLM_FLAGS)
        raw = _make_raw(risk_flags=all_vlm)
        result = normalize_verdict(raw, history_flags=[])
        result_flags = set(result["risk_flags"].split(";"))
        for flag in all_vlm:
            assert flag in result_flags

    def test_no_flags_yields_none_sentinel(self):
        """Guards merge_risk_flags contract: empty VLM + empty history -> 'none'."""
        raw = _make_raw(risk_flags=[])
        result = normalize_verdict(raw, history_flags=[])
        assert result["risk_flags"] == "none"

    def test_risk_flags_as_semicolon_string_parsed(self):
        """Guards line 183-184: string risk_flags is split on semicolon.

        If the SDK or tool-use response delivers risk_flags as a semicolon-delimited
        string instead of a list, the string branch must split it and then filter
        the resulting tokens through VLM_FLAGS — passing valid flags and discarding
        hallucinated ones.
        """
        raw = _make_raw(risk_flags="blurry_image;hallucinated_xyz")
        result = normalize_verdict(raw, history_flags=[])
        assert "blurry_image" in result["risk_flags"]
        assert "hallucinated_xyz" not in result["risk_flags"]
