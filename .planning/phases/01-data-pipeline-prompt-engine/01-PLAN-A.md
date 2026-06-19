---
phase: 01-data-pipeline-prompt-engine
plan: A
type: execute
wave: 1
depends_on: []
files_modified:
  - code/pipeline/__init__.py
  - code/pipeline/data_loader.py
  - code/requirements.txt
autonomous: true
requirements: [PIPE-01, PIPE-03, PIPE-04]
user_setup: []

must_haves:
  truths:
    - "load_claims() returns 44 claim row dicts from dataset/claims.csv"
    - "load_user_history() returns a dict keyed by user_id covering all 47 users"
    - "load_evidence_rules() returns 11 rule dicts; get_relevant_rules('car') returns only all+car rules"
    - "code.pipeline is importable as a package from repo root"
  artifacts:
    - path: "code/pipeline/__init__.py"
      provides: "Package marker so code.pipeline is importable"
    - path: "code/pipeline/data_loader.py"
      provides: "CSV loaders + rule filter + canonical 14-column constant"
      contains: "def get_relevant_rules"
    - path: "code/requirements.txt"
      provides: "Pinned runtime + test dependencies"
      contains: "anthropic"
  key_links:
    - from: "code/pipeline/data_loader.py"
      to: "dataset/claims.csv"
      via: "csv.DictReader with explicit dataset-root path resolution"
      pattern: "DictReader"
---

<objective>
Create the `code/pipeline/` subpackage scaffold and the `data_loader.py` module that loads all three input CSVs and filters evidence rules by claim object. This is the foundational data layer every other Phase 1 module depends on.

Purpose: Establishes the importable subpackage (D-01, D-02) and deterministic CSV loading with O(1) user-history lookup and object-scoped rule filtering. No API calls.
Output: `code/pipeline/__init__.py`, `code/pipeline/data_loader.py`, `code/requirements.txt`.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md
@.planning/research/STACK.md
@.planning/research/ARCHITECTURE.md

<interfaces>
<!-- Canonical 14-column output order (from dataset/sample_claims.csv header). -->
<!-- This list is the single source of truth used by Phase 2 CSV writer and Phase 3 eval. -->
Output columns in exact order:
  user_id, image_paths, user_claim, claim_object,
  evidence_standard_met, evidence_standard_met_reason,
  risk_flags, issue_type, object_part, claim_status,
  claim_status_justification, supporting_image_ids,
  valid_image, severity

claims.csv columns: user_id, image_paths, user_claim, claim_object
user_history.csv columns: user_id, past_claim_count, accept_claim, manual_review_claim,
  rejected_claim, last_90_days_claim_count, history_flags, history_summary
evidence_requirements.csv columns: requirement_id, claim_object, applies_to, minimum_image_evidence
  (claim_object value is one of: "all", "car", "laptop", "package")
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Scaffold subpackage and pin dependencies</name>
  <files>code/pipeline/__init__.py, code/requirements.txt</files>
  <read_first>
    - code/main.py (confirm it is an empty stub — do NOT modify or overwrite it)
    - .planning/research/STACK.md (section "Final Stack Summary" — exact dependency pins)
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (D-01, D-02)
  </read_first>
  <action>
    Create `code/pipeline/__init__.py` as an empty package marker (a module docstring is acceptable; no imports that would trigger side effects).
    Create `code/requirements.txt` with the three runtime dependencies plus pytest for testing, using these exact pins from STACK.md: anthropic>=0.28.0,<1.0 ; scikit-learn>=1.3.0 ; python-dotenv>=1.0.0 ; pytest>=7.0.0. One dependency per line.
    Do NOT touch code/main.py or code/evaluation/. The subpackage must be importable as `code.pipeline` from the repo root (run-from-root convention per D-06).
  </action>
  <verify>
    <automated>test -f code/pipeline/__init__.py && grep -q "anthropic" code/requirements.txt && grep -q "pytest" code/requirements.txt && echo OK</automated>
  </verify>
  <acceptance_criteria>
    - code/pipeline/__init__.py exists
    - code/requirements.txt contains a line starting with "anthropic>=0.28.0"
    - code/requirements.txt contains "scikit-learn", "python-dotenv", and "pytest"
    - code/main.py is unchanged (still the original stub)
  </acceptance_criteria>
  <done>Subpackage marker exists, requirements pinned, main.py untouched.</done>
</task>

<task type="auto">
  <name>Task 2: Implement data_loader.py — CSV loaders, rule filter, column constant</name>
  <files>code/pipeline/data_loader.py</files>
  <read_first>
    - dataset/claims.csv (confirm 4 columns: user_id, image_paths, user_claim, claim_object; 44 data rows)
    - dataset/user_history.csv (confirm key column user_id and history_flags column)
    - dataset/evidence_requirements.csv (confirm claim_object values: all, car, laptop, package; 11 data rows)
    - dataset/sample_claims.csv (confirm the 14-column header order matches the OUTPUT_COLUMNS constant)
    - .planning/research/ARCHITECTURE.md (section 6 "User History Lookup" and section 7 "Evidence Rules Application" for the exact loader signatures)
  </read_first>
  <action>
    Implement `code/pipeline/data_loader.py` using ONLY stdlib csv and pathlib (no pandas, per STACK.md).
    Resolve the dataset directory deterministically relative to the repo root, not os.getcwd(): compute DATASET_DIR as the repo-root `dataset/` directory derived from this file's location (data_loader.py is at code/pipeline/, so repo root is parents[2]). Expose a module-level DATASET_DIR Path and accept an optional path/dir override argument on each loader for testability.
    Define these functions:
      - load_claims(path=DEFAULT) -> list[dict]: reads claims.csv via csv.DictReader, returns list of row dicts (must yield 44 rows).
      - load_user_history(path=DEFAULT) -> dict: returns {row["user_id"]: row for row in DictReader} for O(1) lookup (PIPE-03).
      - load_evidence_rules(path=DEFAULT) -> list[dict]: returns list of all 11 rule dicts.
      - get_relevant_rules(rules: list[dict], claim_object: str) -> list[dict]: returns only rows where r["claim_object"] in ("all", claim_object) (PIPE-04). Must NOT return laptop/package rules for a "car" claim.
    Define module constant OUTPUT_COLUMNS as the ordered list of all 14 output columns exactly as in the <interfaces> block above (PIPE-01 schema source of truth). This constant is consumed by Phase 2/3 — keep it here.
    Open all files with newline="" and encoding="utf-8".
  </action>
  <verify>
    <automated>python3 -c "import sys; sys.path.insert(0,'.'); from code.pipeline import data_loader as d; assert len(d.load_claims())==44; h=d.load_user_history(); assert h['user_005']['history_flags']=='user_history_risk'; r=d.load_evidence_rules(); assert len(r)==11; cr=d.get_relevant_rules(r,'car'); assert all(x['claim_object'] in ('all','car') for x in cr) and not any(x['claim_object'] in ('laptop','package') for x in cr); assert len(d.OUTPUT_COLUMNS)==14 and d.OUTPUT_COLUMNS[0]=='user_id' and d.OUTPUT_COLUMNS[-1]=='severity'; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - data_loader.py contains `def load_claims`, `def load_user_history`, `def load_evidence_rules`, `def get_relevant_rules`
    - data_loader.py contains `OUTPUT_COLUMNS` with exactly 14 entries, first "user_id", last "severity"
    - load_claims() returns 44 dicts; load_user_history() is keyed by user_id; load_evidence_rules() returns 11 dicts
    - get_relevant_rules(rules,'car') contains no row with claim_object in (laptop, package)
    - No `import pandas` anywhere in the file
  </acceptance_criteria>
  <done>All three CSVs load with correct counts; rule filter excludes other objects; 14-column constant defined.</done>
</task>

</tasks>

<verification>
- `python3 -c "import code.pipeline.data_loader"` succeeds from repo root.
- 44 claims, 47-user history dict, 11 evidence rules load without error.
- get_relevant_rules('car') returns only all+car rules.
</verification>

<success_criteria>
PIPE-01 (column constant), PIPE-03 (user history dict), PIPE-04 (rule filter) satisfied. Subpackage importable. No pandas. No API calls.
</success_criteria>

<output>
Create `.planning/phases/01-data-pipeline-prompt-engine/01-A-SUMMARY.md` when done
</output>
