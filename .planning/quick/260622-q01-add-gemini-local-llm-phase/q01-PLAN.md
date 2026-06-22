---
quick_id: q01
slug: add-gemini-local-llm-phase
description: Add Phase 5 to ROADMAP.md — Gemini + Local LLM unified backend
date: 2026-06-22
---

# Plan: Add Phase 5 — Gemini + Local LLM Setup

## Goal

Add a Phase 5 entry to ROADMAP.md that defines a unified LLM provider abstraction supporting Gemini Flash 2.0 and local Ollama models, selectable via an `LLM_BACKEND` env var, and update the Progress table and STATE.md to reflect this planned work.

## Must-Haves

- [ ] Phase 5 appended to ROADMAP.md under `## Phases` list and `## Phase Details` section, using the same structure as all prior phases
- [ ] Progress table in ROADMAP.md updated with a Phase 5 row
- [ ] `### Roadmap Evolution` in STATE.md has a note for Phase 5

## Context

- .planning/ROADMAP.md
- .planning/STATE.md

Key structural facts extracted from ROADMAP.md:
- Phase list entries follow the pattern: `- [ ] **Phase N: Title** - short description`
- Phase Detail sections use: Goal, Depends on, Requirements, Success Criteria (numbered), Plans count, Plans list, UI hint
- Progress table columns: Phase | Plans Complete | Status | Completed
- Phase 4 depends on Phase 2; Phase 5 depends on Phase 4
- Existing requirement ID namespaces: PIPE-*, OUT-*, EVAL-*, SUB-*, D-* (Phase 4 used D-01..D-11 from its CONTEXT.md)
  - Phase 5 uses its own requirement namespace: PROV-01..PROV-06 (no CONTEXT.md exists yet; these are placeholders the planner records for traceability)

---

## Tasks

### Task 1: Append Phase 5 to the `## Phases` list and `## Phase Details` section in ROADMAP.md

**File:** `.planning/ROADMAP.md`

In the `## Phases` section, after the Phase 4 bullet, append:

```
- [ ] **Phase 5: Gemini + Local LLM Setup** - Add a unified LLM provider abstraction (GeminiProvider + OllamaProvider) selectable via LLM_BACKEND env var so the pipeline can run against either Google Gemini Flash 2.0 or a local Ollama model (llama3/mistral) without code changes
```

In the `## Phase Details` section, after the Phase 4 detail block, append the full Phase 5 detail block (exact text below — copy verbatim):

```markdown
### Phase 5: Gemini + Local LLM Setup
**Goal**: A unified LLM provider abstraction sits between main.py and the model backends; setting LLM_BACKEND=gemini (default) calls Gemini Flash 2.0 as before, and setting LLM_BACKEND=ollama routes through the Ollama HTTP API so the full 44-claim pipeline runs locally without any cloud API key
**Depends on**: Phase 4
**Requirements**: PROV-01, PROV-02, PROV-03, PROV-04, PROV-05, PROV-06
**Success Criteria** (what must be TRUE):
  1. `code/pipeline/provider.py` exports a `get_provider(backend: str)` factory that returns either `GeminiProvider` or `OllamaProvider`; both implement the same `generate(claim_row, history_row, relevant_rules) -> tuple` interface (same 5-tuple contract as the current `call_gemini` return)
  2. `GeminiProvider` wraps the existing `call_gemini` logic verbatim — `python code/main.py` with `LLM_BACKEND=gemini` (or unset) produces identical output.csv to Phase 4
  3. `OllamaProvider` calls `POST http://localhost:11434/api/generate` with `model` read from `OLLAMA_MODEL` env var (default `llama3`), sends the same system prompt and user message text (images omitted — Ollama text-only), and parses the JSON response into the same 5-tuple
  4. `code/main.py` reads `LLM_BACKEND` from env at startup and selects the provider via `get_provider()`; `call_gemini` is no longer called directly from `main()`
  5. `pytest code/tests/test_provider.py -x` passes: at minimum, unit tests cover provider factory selection, OllamaProvider request construction (mocked HTTP), and GeminiProvider passthrough
  6. `code/README.md` documents the `LLM_BACKEND`, `OLLAMA_MODEL`, and `OLLAMA_BASE_URL` env vars and gives a one-line Ollama quick-start command (`ollama run llama3`)
**Plans**: 3 plans
Plans:
- [ ] 05-01-PLAN.md — code/pipeline/provider.py: BaseProvider ABC, GeminiProvider (wraps call_gemini), OllamaProvider (httpx POST to Ollama /api/generate, text-only, JSON parse)
- [ ] 05-02-PLAN.md — Wire provider into code/main.py: read LLM_BACKEND env var, call get_provider(), replace direct call_gemini() call with provider.generate(); add OLLAMA_BASE_URL + OLLAMA_MODEL env var reads
- [ ] 05-03-PLAN.md — code/tests/test_provider.py: unit tests for factory, OllamaProvider (mocked httpx), GeminiProvider passthrough; update code/README.md with local LLM setup section
**UI hint**: no
```

**Verify:** `grep -c "Phase 5" .planning/ROADMAP.md` returns at least 3 (appears in Phases list, Phase Details heading, and Progress table after Task 2).

**Done:** Phase 5 block is present with all six fields (Goal, Depends on, Requirements, Success Criteria with 6 numbered items, Plans count, Plans list) matching the format of Phase 3 and Phase 4 blocks.

---

### Task 2: Update the Progress table in ROADMAP.md

**File:** `.planning/ROADMAP.md`

In the `## Progress` section, update the `**Execution Order:**` line to:

```
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5
```

Append a new row to the progress table after the Phase 4 row:

```
| 5. Gemini + Local LLM Setup | 0/3 | Not started | - |
```

**Verify:** `grep "Gemini + Local LLM Setup" .planning/ROADMAP.md` returns one line containing `| 5.`.

**Done:** Progress table has 5 data rows; Phase 5 row shows `0/3 | Not started | -`.

---

### Task 3: Update STATE.md with a Roadmap Evolution note

**File:** `.planning/STATE.md`

Under the `### Roadmap Evolution` section (currently contains one bullet for Phase 4), append:

```
- Phase 5 added: Gemini + Local LLM Setup — unified provider abstraction (GeminiProvider + OllamaProvider) selectable via LLM_BACKEND env var; depends on Phase 4
```

Also update the frontmatter field `total_phases` from `4` to `5`.

**Verify:** `grep "Phase 5 added" .planning/STATE.md` returns one matching line.

**Done:** STATE.md Roadmap Evolution section lists both the Phase 4 and Phase 5 bullets; `total_phases: 5` in frontmatter.

---

## Files Changed

- `.planning/ROADMAP.md`
- `.planning/STATE.md`
