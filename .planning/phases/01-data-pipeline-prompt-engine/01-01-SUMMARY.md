---
phase: 01-data-pipeline-prompt-engine
plan: "01"
subsystem: data-pipeline
tags: [csv, data-loader, pipeline, stdlib, python]
dependency_graph:
  requires: []
  provides: [code.pipeline, data_loader, OUTPUT_COLUMNS, load_claims, load_user_history, load_evidence_rules, get_relevant_rules]
  affects: [01-02, 01-03, phase-2, phase-3]
tech_stack:
  added: [code/pipeline subpackage, stdlib csv + pathlib]
  patterns: [DictReader-based CSV loading, O(1) user history lookup dict, object-scoped rule filter]
key_files:
  created:
    - code/__init__.py
    - code/pipeline/__init__.py
    - code/pipeline/data_loader.py
    - code/requirements.txt
    - .gitignore
  modified: []
decisions:
  - "Resolved repo root via parents[2] of data_loader.py — correct regardless of cwd"
  - "Added code/__init__.py (Rule 3 auto-fix) to make code.pipeline importable"
  - "DATASET_DIR exposed as module-level Path for testability and downstream override"
metrics:
  duration: "~8 minutes"
  completed: "2026-06-19T12:27:13Z"
  tasks_completed: 2
  files_created: 5
---

# Phase 01 Plan 01: Data Pipeline Scaffold — Summary

**One-liner:** stdlib csv loaders for all three input CSVs with O(1) user history dict, object-scoped evidence rule filter, and 14-column OUTPUT_COLUMNS constant — the data foundation for the entire pipeline.

## What Was Built

- `code/pipeline/__init__.py` — package marker making `code.pipeline` importable from repo root
- `code/pipeline/data_loader.py` — four loader/filter functions plus OUTPUT_COLUMNS constant:
  - `load_claims()` — 44 claim row dicts from dataset/claims.csv
  - `load_user_history()` — dict keyed by user_id covering all 47 users (O(1) lookup)
  - `load_evidence_rules()` — 11 rule dicts from evidence_requirements.csv
  - `get_relevant_rules(rules, claim_object)` — filters to "all" + matching object only
  - `OUTPUT_COLUMNS` — ordered 14-column list (source of truth for Phase 2 writer and Phase 3 eval)
- `code/requirements.txt` — pinned: anthropic>=0.28.0,<1.0, scikit-learn>=1.3.0, python-dotenv>=1.0.0, pytest>=7.0.0
- `.gitignore` — excludes __pycache__, .env, build artifacts

## Verification Results

All plan acceptance criteria met:
- `python3 -c "import code.pipeline.data_loader"` succeeds from repo root
- `load_claims()` returns 44 dicts
- `load_user_history()` returns 47-user dict; user_005 has `history_flags == 'user_history_risk'`
- `load_evidence_rules()` returns 11 dicts
- `get_relevant_rules(rules, 'car')` returns only `{all, car}` objects — no laptop/package
- `OUTPUT_COLUMNS` has 14 entries, first `user_id`, last `severity`

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added code/__init__.py to make code a package**
- **Found during:** Task 2 verification
- **Issue:** `from code.pipeline import data_loader` raised `ModuleNotFoundError: No module named 'code.pipeline'; 'code' is not a package` because `code/` had no `__init__.py`
- **Fix:** Created `code/__init__.py` with a module docstring — minimal package marker
- **Files modified:** `code/__init__.py` (new)
- **Commit:** 0808cad

**2. [Rule 2 - Missing] Added .gitignore**
- **Found during:** Task 2 commit staging
- **Issue:** Python `__pycache__/` directories were appearing as untracked after import verification run; no .gitignore existed
- **Fix:** Created `.gitignore` with standard Python exclusions (__pycache__, .pyc, .env, etc.)
- **Files modified:** `.gitignore` (new)
- **Commit:** 0808cad

## Commits

| Task | Commit | Message |
|------|--------|---------|
| Task 1 — Subpackage scaffold + requirements | a3599e8 | chore(01-A): scaffold code.pipeline subpackage and pin dependencies |
| Task 2 — data_loader.py implementation | 0808cad | feat(01-A): implement data_loader.py with CSV loaders, rule filter, column constant |

## Known Stubs

None — all functions load real data from dataset CSVs with no hardcoded or mock values.

## Threat Flags

None — this plan performs only local filesystem reads of project-owned CSV files. No network calls, no user input, no auth paths, no trust boundaries crossed.

## Self-Check: PASSED

Files verified:
- code/__init__.py: FOUND
- code/pipeline/__init__.py: FOUND
- code/pipeline/data_loader.py: FOUND
- code/requirements.txt: FOUND

Commits verified:
- a3599e8: FOUND (chore(01-A): scaffold)
- 0808cad: FOUND (feat(01-A): data_loader)
