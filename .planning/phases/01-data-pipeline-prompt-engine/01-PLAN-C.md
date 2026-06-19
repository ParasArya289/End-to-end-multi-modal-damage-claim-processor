---
phase: 01-data-pipeline-prompt-engine
plan: C
type: execute
wave: 1
depends_on: []
files_modified:
  - code/pipeline/risk_flags.py
autonomous: true
requirements: [RISK-01, RISK-02, RISK-03, RISK-04]
user_setup: []

must_haves:
  truths:
    - "get_history_risk_flags(user_id) returns the deterministic Python-layer flags (user_history_risk, manual_review_required) from user_history.csv BEFORE any VLM call"
    - "A closed vocabulary of VLM-assigned image-grounded flags is defined, including text_instruction_present"
    - "merge_risk_flags joins flags into a deterministic semicolon string with history flags ordered last; empty -> literal 'none'"
  artifacts:
    - path: "code/pipeline/risk_flags.py"
      provides: "Two-layer risk-flag logic: deterministic history layer + VLM vocabulary + serializer"
      contains: "def get_history_risk_flags"
  key_links:
    - from: "code/pipeline/risk_flags.py"
      to: "user_history.csv history_flags column"
      via: "split on semicolon of history_flags value for a looked-up user"
      pattern: "history_flags"
---

<objective>
Implement `risk_flags.py`: the two-layer risk-flag logic. Layer 1 (deterministic Python, pre-VLM) propagates `user_history_risk` and `manual_review_required` from `user_history.csv`. It also defines the closed VLM flag vocabulary (image-grounded flags incl. `text_instruction_present`) and a serializer that produces the exact semicolon-string output format with `none` fallback.

Purpose: Satisfies RISK-01 (deterministic history flags BEFORE VLM call), RISK-02 (defines the VLM-assigned image flag vocabulary), RISK-03 (semicolon string, `"none"` when empty — never empty string), RISK-04 (`text_instruction_present` in the vocabulary). No API calls.
Output: `code/pipeline/risk_flags.py`.

NOTE: RESEARCH (ARCHITECTURE.md §6) suggested letting the VLM decide history flags. We are implementing them as a deterministic Python layer per the LOCKED requirement RISK-01 and the phase CONTEXT — history flags are a lookup, not a judgment.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/REQUIREMENTS.md
@.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md
@.planning/research/PITFALLS.md

<interfaces>
<!-- user_history.csv history_flags values observed: -->
<!--   "none" | "user_history_risk" | "manual_review_required" -->
<!--   | "user_history_risk;manual_review_required" -->

HISTORY_FLAGS (deterministic, RISK-01): user_history_risk, manual_review_required

VLM image-grounded flag vocabulary (RISK-02/RISK-04, from PITFALLS.md §4):
  blurry_image, cropped_or_obstructed, low_light_or_glare, wrong_angle,
  wrong_object, wrong_object_part, damage_not_visible, claim_mismatch,
  possible_manipulation, non_original_image, text_instruction_present

Output serialization (RISK-03, from PITFALLS.md §9):
  - semicolon-joined string, e.g. "wrong_object;claim_mismatch;manual_review_required"
  - empty set of flags serializes to the literal string "none" (NOT "")
  - ordering: image-grounded flags first, then history flags last
    (user_history_risk before manual_review_required)
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Deterministic history-flag layer + flag vocabularies</name>
  <files>code/pipeline/risk_flags.py</files>
  <read_first>
    - dataset/user_history.csv (confirm history_flags values: user_005='user_history_risk', user_013='user_history_risk;manual_review_required', user_001='none')
    - .planning/REQUIREMENTS.md (RISK-01 through RISK-04 exact wording)
    - .planning/research/PITFALLS.md (section "Pitfall 4" risk-flag vocabulary and section "Pitfall 9" ordering rule)
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (RISK-01 is a deterministic Python layer)
  </read_first>
  <behavior>
    - get_history_risk_flags for a user whose history_flags == "user_history_risk;manual_review_required" returns ["user_history_risk","manual_review_required"].
    - get_history_risk_flags for a user whose history_flags == "none" returns [].
    - get_history_risk_flags for an unknown user_id returns [] (no crash).
    - Only the two history-layer flags are ever returned by this function; no image-grounded flags leak in.
  </behavior>
  <action>
    Implement `code/pipeline/risk_flags.py` using stdlib only.
    Define module constants:
      - HISTORY_FLAGS = frozenset/tuple {"user_history_risk", "manual_review_required"} (RISK-01).
      - VLM_FLAGS = the closed image-grounded vocabulary from <interfaces> including text_instruction_present (RISK-02, RISK-04).
    Define get_history_risk_flags(user_id: str, history: dict) -> list[str]: look up the user's row in the history dict (the dict produced by data_loader.load_user_history), read history_flags, split on ";", strip, drop empties and the literal "none", and keep ONLY values that are in HISTORY_FLAGS. Preserve deterministic order: user_history_risk before manual_review_required. Return [] for unknown user or "none". This runs BEFORE any VLM call (RISK-01).
    Import the history dict shape only as data; do not import anthropic or make any network call.
  </action>
  <verify>
    <automated>python3 -c "import sys; sys.path.insert(0,'.'); from code.pipeline import data_loader as d, risk_flags as r; h=d.load_user_history(); assert r.get_history_risk_flags('user_013',h)==['user_history_risk','manual_review_required']; assert r.get_history_risk_flags('user_005',h)==['user_history_risk']; assert r.get_history_risk_flags('user_001',h)==[]; assert r.get_history_risk_flags('nope',h)==[]; assert 'text_instruction_present' in r.VLM_FLAGS; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - risk_flags.py contains `def get_history_risk_flags`, `HISTORY_FLAGS`, `VLM_FLAGS`
    - get_history_risk_flags('user_013', history) == ['user_history_risk','manual_review_required']
    - get_history_risk_flags('user_001', history) == [] and unknown user == []
    - 'text_instruction_present' in VLM_FLAGS (RISK-04)
    - No `import anthropic` and no network call in the file
  </acceptance_criteria>
  <done>History flags are deterministically derived pre-VLM; both flag vocabularies defined.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: merge_risk_flags serializer with ordering and 'none' fallback</name>
  <files>code/pipeline/risk_flags.py</files>
  <read_first>
    - code/pipeline/risk_flags.py (the constants and history function from Task 1)
    - .planning/research/PITFALLS.md (section "Pitfall 9" — ordering: image flags first, history flags last; "none" not empty string)
  </read_first>
  <behavior>
    - merge_risk_flags(vlm_flags=["wrong_object","claim_mismatch"], history_flags=["manual_review_required"]) -> "wrong_object;claim_mismatch;manual_review_required" (history last).
    - merge_risk_flags([], []) -> "none" (literal string, not empty).
    - Duplicate flags across the two layers are de-duplicated, order preserved.
    - Input list ["none"] or containing "none" sentinels does not emit a stray "none" alongside real flags.
  </behavior>
  <action>
    Add merge_risk_flags(vlm_flags: list[str], history_flags: list[str]) -> str. Concatenate vlm_flags (image-grounded, first) then history_flags (last), drop any "none"/empty sentinels, de-duplicate while preserving first-seen order, and join with ";". If the result is empty, return the literal string "none" (RISK-03 — never return ""). Do not sort alphabetically; preserve the image-first/history-last order from the inputs.
  </action>
  <verify>
    <automated>python3 -c "import sys; sys.path.insert(0,'.'); from code.pipeline import risk_flags as r; assert r.merge_risk_flags(['wrong_object','claim_mismatch'],['manual_review_required'])=='wrong_object;claim_mismatch;manual_review_required'; assert r.merge_risk_flags([],[])=='none'; assert r.merge_risk_flags(['none'],[])=='none'; assert r.merge_risk_flags(['blurry_image'],['user_history_risk'])=='blurry_image;user_history_risk'; assert r.merge_risk_flags(['user_history_risk'],['user_history_risk'])=='user_history_risk'; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - risk_flags.py contains `def merge_risk_flags`
    - merge_risk_flags(['wrong_object','claim_mismatch'],['manual_review_required']) == 'wrong_object;claim_mismatch;manual_review_required'
    - merge_risk_flags([], []) == 'none'
    - merge_risk_flags(['none'], []) == 'none'
    - Duplicate flag across layers appears once (merge_risk_flags(['user_history_risk'],['user_history_risk']) == 'user_history_risk')
  </acceptance_criteria>
  <done>Serializer emits deterministic semicolon string with history-last ordering and 'none' fallback.</done>
</task>

</tasks>

<verification>
- History flags derived deterministically from user_history.csv pre-VLM (RISK-01).
- VLM flag vocabulary defined incl. text_instruction_present (RISK-02, RISK-04).
- merge_risk_flags yields semicolon string, 'none' when empty (RISK-03), history flags last.
</verification>

<success_criteria>
RISK-01, RISK-02, RISK-03, RISK-04 satisfied. No API calls. Deterministic ordering.
</success_criteria>

<output>
Create `.planning/phases/01-data-pipeline-prompt-engine/01-C-SUMMARY.md` when done
</output>
