---
phase: 01-data-pipeline-prompt-engine
plan: E
type: tdd
wave: 2
depends_on: [01-A, 01-B, 01-C, 01-D]
files_modified:
  - code/pipeline/tests/__init__.py
  - code/pipeline/tests/conftest.py
  - code/pipeline/tests/test_data_loader.py
  - code/pipeline/tests/test_image_encoder.py
  - code/pipeline/tests/test_risk_flags.py
  - code/pipeline/tests/test_prompt_builder.py
autonomous: true
requirements: [PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-06, PIPE-07, PIPE-08, PROMPT-01, PROMPT-02, PROMPT-03, PROMPT-04, PROMPT-05, PROMPT-06, PROMPT-07, RISK-01, RISK-02, RISK-03, RISK-04]
user_setup: []

must_haves:
  truths:
    - "pytest discovers and runs the suite from repo root and exits 0"
    - "Tests cover all four pipeline modules using the real dataset files (no fixtures, no API calls)"
    - "The five Phase 1 ROADMAP success criteria each have a corresponding passing test"
  artifacts:
    - path: "code/pipeline/tests/test_prompt_builder.py"
      provides: "Prompt + tool schema + user message tests"
      contains: "def test_"
    - path: "code/pipeline/tests/conftest.py"
      provides: "sys.path setup so code.pipeline imports from repo root"
  key_links:
    - from: "code/pipeline/tests/conftest.py"
      to: "code.pipeline modules"
      via: "repo-root sys.path insertion for import"
      pattern: "sys.path"
---

<objective>
Create the pytest suite (in `code/pipeline/tests/`, per D-05) that validates all four Phase 1 modules against the real dataset (D-06), with no API calls (D-07). The suite is the executable proof that the five Phase 1 ROADMAP success criteria hold.

Purpose: Locks behavior for data_loader, image_encoder, risk_flags, and prompt_builder. Verifies the phase success criteria as runnable tests. This is the phase's regression gate before Phase 2 wiring.
Output: tests under `code/pipeline/tests/`.

NOTE: pytest is not yet installed in the environment. Task 1 installs dependencies from code/requirements.txt before running the suite.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/ROADMAP.md
@.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md
@.planning/research/PITFALLS.md

<interfaces>
<!-- Modules under test (all from code.pipeline). -->
data_loader: load_claims(), load_user_history(), load_evidence_rules(),
  get_relevant_rules(rules, claim_object), OUTPUT_COLUMNS
image_encoder: encode_image(path), image_id(path), build_image_blocks(image_paths)
risk_flags: get_history_risk_flags(user_id, history), merge_risk_flags(vlm, history),
  HISTORY_FLAGS, VLM_FLAGS
prompt_builder: build_system_prompt(), INOCULATION_SECTION / build_inoculation_section(),
  VERDICT_TOOL, build_user_message(claim_row, history_row, relevant_rules)

<!-- Phase 1 ROADMAP success criteria mapped to tests: -->
  SC1: load all CSVs, correct counts (44 claims, 11 rules) -> test_data_loader
  SC2: encoder returns base64 blocks + labeled IDs -> test_image_encoder
  SC3: get_relevant_rules('car') excludes laptop/package -> test_data_loader
  SC4: build_system_prompt has inoculation + enum defs -> test_prompt_builder
  SC5: build_user_message ordered content list -> test_prompt_builder
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Install deps + test package scaffold + conftest path setup</name>
  <files>code/pipeline/tests/__init__.py, code/pipeline/tests/conftest.py</files>
  <read_first>
    - code/requirements.txt (the pinned deps including pytest — produced by Plan A)
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (D-05 tests location, D-06 use real dataset)
  </read_first>
  <action>
    Install dependencies so pytest is available: run `python3 -m pip install -r code/requirements.txt` (or the venv-equivalent). pytest was confirmed missing in the planning environment, so this install MUST happen before tests can run.
    Create `code/pipeline/tests/__init__.py` (empty package marker).
    Create `code/pipeline/tests/conftest.py` that inserts the repo root onto sys.path (compute repo root from conftest location: tests is at code/pipeline/tests/, root = parents[3]) so `import code.pipeline.<module>` resolves when pytest is invoked from repo root. Do NOT mock or stub the dataset — tests read the real files (D-06).
  </action>
  <verify>
    <automated>python3 -m pytest --version && test -f code/pipeline/tests/conftest.py && test -f code/pipeline/tests/__init__.py && echo OK</automated>
  </verify>
  <acceptance_criteria>
    - `python3 -m pytest --version` exits 0 (pytest installed)
    - code/pipeline/tests/__init__.py and code/pipeline/tests/conftest.py exist
    - conftest.py contains a sys.path insertion referencing the repo root
  </acceptance_criteria>
  <done>pytest installed; test package scaffolded; imports resolve from repo root.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Tests for data_loader, image_encoder, risk_flags</name>
  <files>code/pipeline/tests/test_data_loader.py, code/pipeline/tests/test_image_encoder.py, code/pipeline/tests/test_risk_flags.py</files>
  <read_first>
    - code/pipeline/data_loader.py
    - code/pipeline/image_encoder.py
    - code/pipeline/risk_flags.py
    - dataset/user_history.csv (for known-value assertions: user_005, user_013, user_001)
  </read_first>
  <behavior>
    - test_data_loader: load_claims() len == 44; load_evidence_rules() len == 11; load_user_history() keyed by user_id and contains 'user_001'; get_relevant_rules(rules,'car') has no laptop/package rows and includes 'all' rows (SC1, SC3); OUTPUT_COLUMNS has 14 entries in exact order (PIPE-01).
    - test_image_encoder: encode_image('images/test/case_001/img_1.jpg') returns base64 image block with media_type image/jpeg and non-empty data; image_id strips extension; build_image_blocks(3-image string) returns 6 blocks with [img_1]/[img_2]/[img_3] labels before each image; 1-image returns 2 blocks (SC2, PIPE-02, PIPE-06).
    - test_risk_flags: get_history_risk_flags('user_013',history)==['user_history_risk','manual_review_required']; ('user_001')==[]; unknown user==[]; merge_risk_flags([],[])=='none'; merge_risk_flags(['wrong_object'],['manual_review_required'])=='wrong_object;manual_review_required'; 'text_instruction_present' in VLM_FLAGS (RISK-01..04).
  </behavior>
  <action>
    Write the three test modules under code/pipeline/tests/ using pytest. Import the modules under test as `from code.pipeline import data_loader, image_encoder, risk_flags`. Use the real dataset via the loaders (D-06) — no separate fixtures, no API calls (D-07). Encode at least one real image from dataset/images/test/ to confirm base64 output shape. Assert exact known values from user_history.csv (user_005, user_013, user_001). Cover the OUTPUT_COLUMNS order and the 'car' rule filter explicitly.
  </action>
  <verify>
    <automated>python3 -m pytest code/pipeline/tests/test_data_loader.py code/pipeline/tests/test_image_encoder.py code/pipeline/tests/test_risk_flags.py -q</automated>
  </verify>
  <acceptance_criteria>
    - All three test files contain `def test_` functions and `from code.pipeline import`
    - `python3 -m pytest code/pipeline/tests/test_data_loader.py code/pipeline/tests/test_image_encoder.py code/pipeline/tests/test_risk_flags.py` exits 0
    - test_data_loader asserts len(load_claims())==44 and len(load_evidence_rules())==11 and the 'car' filter exclusion
    - test_image_encoder asserts a base64 image block shape and the 6-block / [img_N] labeling
    - test_risk_flags asserts the user_013 two-flag list, the 'none' fallback, and text_instruction_present in VLM_FLAGS
  </acceptance_criteria>
  <done>data_loader, image_encoder, risk_flags fully covered against real data; suite green.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Tests for prompt_builder + full-suite green gate</name>
  <files>code/pipeline/tests/test_prompt_builder.py</files>
  <read_first>
    - code/pipeline/prompt_builder.py
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (D-08 verbatim inoculation text, D-09 independent section)
    - .planning/ROADMAP.md (Phase 1 Success Criteria 4 and 5)
  </read_first>
  <behavior>
    - test_system_prompt: build_system_prompt() is non-empty; contains the verbatim D-08 inoculation sentence; contains 'supported','contradicted','not_enough_information' and both 'none' and 'unknown' (severity) and the word 'English' (SC4, PROMPT-02/03/04, PIPE-08).
    - test_inoculation_independent: the inoculation constant/function output is a substring of build_system_prompt() and can be retrieved on its own (D-09).
    - test_tool_schema: VERDICT_TOOL name=='submit_claim_verdict'; required lists all 10 model fields; claim_status/severity/issue_type enums match the allowed lists (PROMPT-01, PROMPT-07).
    - test_user_message_order: for a real 'car' claim row, build_user_message returns a list whose first block is the history text, whose middle contains object-filtered rule bullets (no REQ_LAPTOP/REQ_PACKAGE) and image blocks, and whose last block is the task instruction referencing submit_claim_verdict (SC5, PROMPT-05, PROMPT-06, PIPE-07).
  </behavior>
  <action>
    Write code/pipeline/tests/test_prompt_builder.py using pytest. Import `from code.pipeline import data_loader, prompt_builder`. Build a real user message from claims[0] + its history row + get_relevant_rules for its claim_object (D-06). Assert the locked section ordering (history first, task instruction last) and the claim_object rule filtering (no laptop/package requirement_ids in a car claim). Assert the inoculation section is independently retrievable and present in the full prompt. Assert the tool schema enum constraints.
    Then run the FULL suite to confirm all four modules pass together as the phase regression gate.
  </action>
  <verify>
    <automated>python3 -m pytest code/pipeline/tests/ -q</automated>
  </verify>
  <acceptance_criteria>
    - test_prompt_builder.py contains `def test_` functions and `from code.pipeline import`
    - Asserts the verbatim D-08 inoculation sentence appears in build_system_prompt() output and is independently retrievable
    - Asserts VERDICT_TOOL claim_status enum == ['supported','contradicted','not_enough_information']
    - Asserts build_user_message first block is history text and last block references 'submit_claim_verdict', with no REQ_LAPTOP/REQ_PACKAGE in a car claim
    - `python3 -m pytest code/pipeline/tests/` exits 0 (entire Phase 1 suite green)
  </acceptance_criteria>
  <done>prompt_builder covered; the five Phase 1 success criteria are proven by passing tests; full suite green.</done>
</task>

</tasks>

<verification>
- `python3 -m pytest code/pipeline/tests/` exits 0 from repo root.
- All four modules tested against real dataset; no API calls.
- Each of the five Phase 1 ROADMAP success criteria has a corresponding passing test.
</verification>

<success_criteria>
Full Phase 1 module suite passes. Tests use real dataset (D-06), live in code/pipeline/tests/ (D-05), make no API calls (D-07). All Phase 1 requirement IDs exercised by at least one assertion.
</success_criteria>

<output>
Create `.planning/phases/01-data-pipeline-prompt-engine/01-E-SUMMARY.md` when done
</output>
