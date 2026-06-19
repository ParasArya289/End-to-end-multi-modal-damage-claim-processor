"""Tests for code.pipeline.data_loader — SC1 and SC3 Phase 1 success criteria."""
import pytest
from code.pipeline import data_loader as d


def test_load_claims_count():
    """SC1: load_claims() returns exactly 44 rows."""
    claims = d.load_claims()
    assert len(claims) == 44


def test_load_claims_fields():
    claims = d.load_claims()
    row = claims[0]
    assert set(row.keys()) >= {"user_id", "image_paths", "user_claim", "claim_object"}


def test_load_evidence_rules_count():
    """SC1: load_evidence_rules() returns exactly 11 rows."""
    rules = d.load_evidence_rules()
    assert len(rules) == 11


def test_load_user_history_keyed_by_user_id():
    """SC1: load_user_history() returns dict keyed by user_id."""
    hist = d.load_user_history()
    assert isinstance(hist, dict)
    assert "user_001" in hist


def test_load_user_history_count():
    hist = d.load_user_history()
    assert len(hist) == 47


def test_get_relevant_rules_car_excludes_laptop_and_package():
    """SC3: get_relevant_rules('car') excludes laptop/package rules."""
    rules = d.load_evidence_rules()
    car_rules = d.get_relevant_rules(rules, "car")
    req_ids = [r["requirement_id"] for r in car_rules]
    assert not any("LAPTOP" in rid for rid in req_ids)
    assert not any("PACKAGE" in rid for rid in req_ids)


def test_get_relevant_rules_car_includes_all_rules():
    """SC3: car filter includes 'all' (universal) rules."""
    rules = d.load_evidence_rules()
    all_rules = [r for r in rules if r["claim_object"] == "all"]
    car_rules = d.get_relevant_rules(rules, "car")
    for r in all_rules:
        assert r in car_rules


def test_get_relevant_rules_excludes_other_objects():
    """Rules for a different claim_object do not appear in car results."""
    rules = d.load_evidence_rules()
    car_rules = d.get_relevant_rules(rules, "car")
    for r in car_rules:
        assert r["claim_object"] in ("all", "car")


def test_output_columns_count_and_order():
    """PIPE-01: OUTPUT_COLUMNS has exactly 14 entries in canonical order."""
    assert len(d.OUTPUT_COLUMNS) == 14
    assert d.OUTPUT_COLUMNS[0] == "user_id"
    assert d.OUTPUT_COLUMNS[-1] == "severity"


def test_output_columns_contains_required_fields():
    expected = {
        "user_id", "image_paths", "user_claim", "claim_object",
        "evidence_standard_met", "evidence_standard_met_reason",
        "risk_flags", "issue_type", "object_part", "claim_status",
        "claim_status_justification", "supporting_image_ids",
        "valid_image", "severity",
    }
    assert set(d.OUTPUT_COLUMNS) == expected
