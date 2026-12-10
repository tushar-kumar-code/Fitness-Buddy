# Workout Response Reliability — Implementation Plan

## Overview

**Goal:** Fix two prompt-level weaknesses in `prompts.py` and add a genuine pytest
test suite (`tests/test_workout_reliability.py`) that verifies all six requirements
against the deterministic Python code (no live API calls needed).

**Scope:** Two files change — `prompts.py` and a new test file.
`app.py`, `guardrails.py`, `watsonx_client.py`, and all UI code are **unchanged**.

**Architecture:** No changes. Existing session state, intent detection, guardrail
checks, and UI flow are preserved exactly.

---

## Gap Analysis (from code inspection)

| Fix | Current state | Gap |
|---|---|---|
| 1 — Exactly N workout days | Prompt: "exactly {d} days" (firm). Guardrail: warns if count > max_days. | No gap. Already correct. |
| 2 — Respect workout duration | Prompt uses `~{warmup}`, `~{work_time}`, `~{cooldown}` — tilde makes it approximate. | Remove `~`; use exact integers. |
| 3 — Time breakdown sums to total | Arithmetic is correct (`work_time = t - warmup - cooldown`) but `~` lets model ignore it. | Same fix as Fix 2. |
| 4 — No equipment exercises (Bench Press) | Prompt lists weights/machines but NOT "bench press" explicitly. Guardrail flags it post-hoc. | Add "bench press" (and similar compound lifts) to the forbidden list in the no-equipment prompt text. |
| 5 — Bodyweight exercises allowed | Prompt explicitly lists push-ups, squats, lunges, wall-sits as allowed. Guardrail excludes wall-sit from equipment terms. | No gap. Already correct. |
| 6 — No exercises on rest days | Prompt: "Rest days must NOT contain any structured exercises, sets, or reps." Guardrail: Check 2 scans rest-day sections. | No gap. Already correct. |
| Tests | No test files exist. | New `tests/test_workout_reliability.py`. |

---

## Sub-Tasks

---

### Sub-Task 1 — Tighten the duration prompt instruction (`prompts.py`)

**Status:** `[ ] pending`

**Intent:**
Remove the `~` approximation markers from the session-duration instruction in
`build_user_context()` so the model receives exact minute values as hard
requirements, not soft suggestions.  Also replace "must fit within" (permissive)
with "must total exactly" (strict) and add an explicit sum check sentence.

**Relevant context:**
- File: `prompts.py`
- Function: `build_user_context()`, lines 317–332
- Current text (the duration block):

```
f"IMPORTANT — Session duration: Each workout session must fit "
f"within {t} minutes total, structured as follows: "
f"~{warmup} min warm-up, ~{work_time} min of exercises + rest "
f"intervals (e.g. 40 seconds work / 20 seconds rest per exercise "
f"or ~60–90 seconds rest between sets), ~{cooldown} min cool-down. "
f"Select only as many exercises as realistically fit in {work_time} "
f"minutes of working time. "
f"Do NOT design sessions that exceed {t} minutes total."
```

**What to change:**
- Replace every `~` with the exact integer.
- Change "must fit within" → "must total exactly".
- Change "Do NOT design sessions that exceed {t} minutes" → "The three segments
  must add up to exactly {t} minutes: {warmup} + {work_time} + {cooldown} = {t}."
- Keep all other wording.

**Expected Outcomes:**
- `build_user_context({"age": 25}, {"workout_time_min": 30})` returns a string
  containing "exactly 30 minutes" (or "total exactly 30").
- No `~` characters appear in the duration segment of the returned string.
- The string contains the exact breakdown numbers (3, 24, 3 for a 30-minute session).

**Todo List:**
1. Open `prompts.py` and locate the duration block (lines ~317–332).
2. Replace the f-string to remove all `~` and use exact imperatives.
3. Confirm the arithmetic: `warmup = max(3, t // 10)`, `cooldown = max(3, t // 10)`,
   `work_time = t - warmup - cooldown` — these sum to `t` by construction.

---

### Sub-Task 2 — Add "bench press" and compound lifts to the no-equipment forbidden list (`prompts.py`)

**Status:** `[ ] pending`

**Intent:**
The no-equipment prompt instruction at lines 291–303 of `build_user_context()`
lists free weights and gym machines but does not explicitly name compound barbell
lifts (bench press, deadlift, overhead press, lat pulldown).  These are already
in the guardrails post-generation check, but the model should be instructed
upfront so it does not generate them in the first place.

**Relevant context:**
- File: `prompts.py`
- Function: `build_user_context()`, lines 291–303
- Current forbidden list in the no-equipment text:
  "Do NOT suggest dumbbells, barbells, kettlebells, resistance bands, pull-up bars,
  or any gym equipment. Do NOT use household props such as chairs, tables, or benches
  as a substitute for equipment."

**What to change:**
Extend the "Do NOT suggest" sentence to also name the most common compound lifts
that require equipment: bench press, overhead press, deadlift, lat pulldown,
leg press.  Keep the existing wording intact around it.

**Expected Outcomes:**
- `build_user_context({}, {"equipment": "No equipment"})` returns a string
  containing "bench press" in a prohibition context (i.e. "Do NOT suggest … bench press").
- The allowed exercises list (push-ups, squats, lunges, planks, etc.) is unchanged.

**Todo List:**
1. Locate the no-equipment text block in `build_user_context()`.
2. Extend the "Do NOT suggest" sentence to include named compound lifts.
3. Do not remove any existing forbidden terms.

---

### Sub-Task 3 — Add regression tests (`tests/test_workout_reliability.py`)

**Status:** `[ ] pending`

**Intent:**
Create a pytest test file that verifies all six fix requirements against the
deterministic Python functions.  Tests must not make live API calls.  They test
`build_user_context()` (prompt correctness) and `validate_response()` (guardrail
correctness) only.

**What is being tested:**

| Test | Target function | What it verifies |
|---|---|---|
| `test_exact_workout_days_in_prompt` | `build_user_context` | Prompt contains "exactly 4" (or the saved N) for workout days |
| `test_rest_days_in_prompt` | `build_user_context` | Prompt says remaining (7-N) days are labelled "Rest Day" |
| `test_duration_no_tilde` | `build_user_context` | No `~` appears in the duration segment |
| `test_duration_exact_total` | `build_user_context` | Prompt contains the exact total minutes (e.g. "30") in a strict context |
| `test_duration_breakdown_sums` | `build_user_context` | The three segment values (warmup + work + cooldown) sum to t |
| `test_bench_press_forbidden_in_prompt` | `build_user_context` | "bench press" appears in a prohibition context in no-equipment prompts |
| `test_bodyweight_exercises_allowed_in_prompt` | `build_user_context` | squats, push-ups, lunges, planks, wall-sits are listed as allowed |
| `test_no_exercises_on_rest_days_prompt` | `build_user_context` | Prompt says rest days must not contain exercises/sets/reps |
| `test_guardrail_flags_too_many_days` | `validate_response` | Warning issued when response lists more workout days than saved |
| `test_guardrail_no_false_positive_exact_days` | `validate_response` | No warning when response lists exactly the saved number of workout days |
| `test_guardrail_flags_equipment_in_no_equip_plan` | `validate_response` | Warning issued when "bench press" appears in a no-equipment response |
| `test_guardrail_allows_bodyweight_in_no_equip_plan` | `validate_response` | No warning when response contains only push-ups, squats, lunges, wall-sits |
| `test_guardrail_flags_exercises_on_rest_day` | `validate_response` | Warning issued when rest-day section contains exercise action words |
| `test_guardrail_clean_rest_day_no_warning` | `validate_response` | No warning when rest-day section contains only "Rest and recover" |

**Expected Outcomes:**
- All 14 tests pass when run with `pytest tests/test_workout_reliability.py -v`.
- No tests make network calls or import `watsonx_client`.
- Test file is self-contained and runnable without a `.env` file.

**Todo List:**
1. Create `tests/` directory.
2. Create `tests/__init__.py` (empty).
3. Write `tests/test_workout_reliability.py` with all 14 test functions.
4. Run `pytest tests/test_workout_reliability.py -v` and report exact output.
5. Fix any failures before reporting results.

---

## Files Changed

| File | Change type | Reason |
|---|---|---|
| `prompts.py` | Edit (2 targeted changes) | Sub-Tasks 1 and 2 |
| `tests/__init__.py` | New (empty) | Make tests/ a Python package |
| `tests/test_workout_reliability.py` | New | Sub-Task 3 |

**Unchanged:** `app.py`, `guardrails.py`, `watsonx_client.py`, `requirements.txt`,
`README.md`, `.env`, `.env.example`, `.gitignore`

---

## Implementation Order

Sub-Tasks must be done in this order:

```
Sub-Task 1 (prompts.py duration fix)
  → Sub-Task 2 (prompts.py equipment fix)
    → Sub-Task 3 (tests — verify both fixes)
```

Tests are written last because they verify the final state of `prompts.py`.

---

## Verification

After all sub-tasks are complete, the agent must run:

```powershell
cd "C:\Users\DSS\Documents\IBM Project\Fitness Buddy"
pytest tests/test_workout_reliability.py -v
```

And paste the **actual terminal output** in the completion report.
A test is only considered passing if the terminal shows `PASSED` next to it.
No test result may be claimed without that evidence.
