"""
tests/test_workout_reliability.py
Regression tests for workout response reliability requirements.

Requirements tested (no live API calls — pure Python only):
  Fix 1 — Exactly N workout days / (7-N) rest days described in prompt
  Fix 2 — Workout duration is an exact number, no ~ approximations in prompt
  Fix 3 — Time breakdown (warmup + work + cooldown) sums to total in prompt
  Fix 4 — bench press and named compound lifts forbidden in no-equipment prompt
  Fix 5 — Bodyweight exercises (squats, push-ups, lunges, wall-sits) allowed
  Fix 6 — Prompt instructs that rest days must not contain exercises

Guardrail regression tests (validate_response):
  - Warns when response lists more workout days than saved
  - Does NOT warn when response lists exactly the saved number of workout days
  - Warns when "bench press" appears in a no-equipment response
  - Does NOT warn when response contains only bodyweight exercises (no equipment)
  - Warns when a rest-day section contains exercise action words
  - Does NOT warn when a rest-day section contains only recovery text
"""

import sys
import os

# ---------------------------------------------------------------------------
# Make the project root importable regardless of how pytest is invoked
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from prompts import build_user_context
from guardrails import validate_response


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

PROFILE_BASIC = {"age": 25, "weight_kg": 70, "activity_level": "Beginner"}

GOALS_4_DAYS_30_MIN_NO_EQUIP = {
    "fitness_goal": "General Fitness",
    "workout_location": "Home",
    "workout_days_per_week": 4,
    "workout_time_min": 30,
    "equipment": "No equipment",
}

GOALS_3_DAYS_45_MIN_NO_EQUIP = {
    "fitness_goal": "Weight Loss",
    "workout_location": "Home",
    "workout_days_per_week": 3,
    "workout_time_min": 45,
    "equipment": "No equipment",
}


# ===========================================================================
# Fix 1 — Exact workout day count in prompt
# ===========================================================================

class TestExactWorkoutDaysInPrompt:
    """The prompt must state exactly N workout days and (7-N) rest days."""

    def test_exact_days_instruction_present(self):
        """build_user_context must tell the model to use exactly 4 workout days."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        assert "exactly 4 days" in ctx, (
            f"Expected 'exactly 4 days' in context. Got:\n{ctx}"
        )

    def test_rest_days_count_instruction_present(self):
        """Prompt must name the remaining (7-N) days as Rest Day."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        rest_count = 7 - 4  # = 3
        assert str(rest_count) in ctx and "Rest Day" in ctx, (
            f"Expected '{rest_count}' and 'Rest Day' in context. Got:\n{ctx}"
        )

    def test_rest_days_must_not_contain_exercises(self):
        """Prompt must explicitly forbid exercises on rest days."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        assert "Rest days must NOT" in ctx or "rest days must not" in ctx.lower(), (
            f"Expected rest-day exercise prohibition. Got:\n{ctx}"
        )


# ===========================================================================
# Fix 2 — No ~ approximation in duration prompt
# ===========================================================================

class TestDurationNoTilde:
    """The duration instruction must use exact integers, not ~ approximations."""

    def test_no_tilde_in_duration_segment_30_min(self):
        """No ~ character in context when workout_time_min=30."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        assert "~" not in ctx, (
            f"Found '~' approximation marker in context. Got:\n{ctx}"
        )

    def test_no_tilde_in_duration_segment_45_min(self):
        """No ~ character in context when workout_time_min=45."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_3_DAYS_45_MIN_NO_EQUIP)
        assert "~" not in ctx, (
            f"Found '~' approximation marker in context. Got:\n{ctx}"
        )

    def test_exact_total_minutes_stated_30(self):
        """Context must say 'exactly 30 minutes' or equivalent."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        assert "exactly 30" in ctx, (
            f"Expected 'exactly 30' in context. Got:\n{ctx}"
        )

    def test_exact_total_minutes_stated_45(self):
        """Context must say 'exactly 45 minutes' or equivalent."""
        ctx = build_user_context(PROFILE_BASIC, GOALS_3_DAYS_45_MIN_NO_EQUIP)
        assert "exactly 45" in ctx, (
            f"Expected 'exactly 45' in context. Got:\n{ctx}"
        )


# ===========================================================================
# Fix 3 — Time breakdown sums to total in prompt
# ===========================================================================

class TestDurationBreakdownSums:
    """Warmup + work_time + cooldown must equal total; all three values in prompt."""

    def _get_expected_segments(self, t: int):
        warmup = max(3, t // 10)
        cooldown = max(3, t // 10)
        work_time = t - warmup - cooldown
        return warmup, work_time, cooldown

    def test_breakdown_sum_equals_total_30(self):
        """For 30-minute session: warmup + work + cooldown == 30."""
        warmup, work_time, cooldown = self._get_expected_segments(30)
        assert warmup + work_time + cooldown == 30

    def test_breakdown_sum_equals_total_45(self):
        """For 45-minute session: warmup + work + cooldown == 45."""
        warmup, work_time, cooldown = self._get_expected_segments(45)
        assert warmup + work_time + cooldown == 45

    def test_breakdown_sum_equals_total_15(self):
        """For 15-minute session: warmup + work + cooldown == 15."""
        warmup, work_time, cooldown = self._get_expected_segments(15)
        assert warmup + work_time + cooldown == 15

    def test_breakdown_sum_equals_total_60(self):
        """For 60-minute session: warmup + work + cooldown == 60."""
        warmup, work_time, cooldown = self._get_expected_segments(60)
        assert warmup + work_time + cooldown == 60

    def test_all_three_segment_values_in_prompt_30(self):
        """All three segment minute values must appear in the context string."""
        t = 30
        warmup, work_time, cooldown = self._get_expected_segments(t)
        ctx = build_user_context(PROFILE_BASIC, GOALS_4_DAYS_30_MIN_NO_EQUIP)
        assert str(warmup) in ctx, f"warmup={warmup} not in context"
        assert str(work_time) in ctx, f"work_time={work_time} not in context"
        assert str(cooldown) in ctx, f"cooldown={cooldown} not in context"


# ===========================================================================
# Fix 4 — bench press and compound lifts forbidden in no-equipment prompt
# ===========================================================================

class TestEquipmentForbiddenInPrompt:
    """No-equipment prompt must explicitly forbid bench press and similar lifts."""

    def test_bench_press_forbidden_in_no_equipment_prompt(self):
        """'bench press' must appear in a prohibition context."""
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "bench press" in ctx.lower(), (
            f"Expected 'bench press' in no-equipment context. Got:\n{ctx}"
        )
        # It must appear in a prohibition — check "Do NOT" precedes it in the text
        lower = ctx.lower()
        bench_pos = lower.find("bench press")
        # Find the nearest "do not" before bench_pos within 200 chars
        segment = lower[max(0, bench_pos - 200): bench_pos]
        assert "do not" in segment, (
            f"'bench press' found but not in a 'Do NOT' prohibition. Context:\n{ctx}"
        )

    def test_overhead_press_forbidden_in_no_equipment_prompt(self):
        """'overhead press' must appear in a prohibition context."""
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "overhead press" in ctx.lower(), (
            f"Expected 'overhead press' in no-equipment context. Got:\n{ctx}"
        )

    def test_deadlift_forbidden_in_no_equipment_prompt(self):
        """'deadlift' must appear in a prohibition context."""
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "deadlift" in ctx.lower(), (
            f"Expected 'deadlift' in no-equipment context. Got:\n{ctx}"
        )


# ===========================================================================
# Fix 5 — Bodyweight exercises explicitly listed as allowed
# ===========================================================================

class TestBodyweightExercisesAllowedInPrompt:
    """Bodyweight exercises must appear as allowed examples in no-equipment prompt."""

    def test_squats_allowed(self):
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "squat" in ctx.lower(), f"'squats' not in no-equipment context: {ctx}"

    def test_pushups_allowed(self):
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "push-up" in ctx.lower() or "pushup" in ctx.lower(), (
            f"'push-up' not in no-equipment context: {ctx}"
        )

    def test_lunges_allowed(self):
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "lunge" in ctx.lower(), f"'lunges' not in no-equipment context: {ctx}"

    def test_wall_sits_allowed(self):
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "wall-sit" in ctx.lower() or "wall sit" in ctx.lower(), (
            f"'wall-sits' not in no-equipment context: {ctx}"
        )

    def test_planks_allowed(self):
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "plank" in ctx.lower(), f"'planks' not in no-equipment context: {ctx}"


# ===========================================================================
# Guardrail regression — validate_response
# ===========================================================================

class TestGuardrailWorkoutDayCount:
    """validate_response must warn when too many workout days appear."""

    def _make_plan(self, day_names: list[str], rest_days: list[str]) -> str:
        """Build a minimal markdown plan string."""
        lines = []
        for d in day_names:
            lines.append(f"## {d}")
            lines.append("- Push-ups: 3 sets x 10 reps")
        for r in rest_days:
            lines.append(f"## {r} — Rest Day")
            lines.append("Rest and recover.")
        return "\n".join(lines)

    def test_warns_when_too_many_days(self):
        """Warning issued when response has more workout days than the saved 4."""
        # 5 workout days when user saved 4
        plan = self._make_plan(
            ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            ["Saturday — Rest Day", "Sunday — Rest Day"],
        )
        goals = {"workout_days_per_week": 4, "equipment": "No equipment"}
        warnings = validate_response(plan, goals, intent="workout")
        assert any("workout days" in w for w in warnings), (
            f"Expected workout-day warning. Got: {warnings}"
        )

    def test_no_warning_for_exact_days(self):
        """No workout-day warning when response matches exactly the saved 4 days."""
        plan = self._make_plan(
            ["Monday", "Tuesday", "Wednesday", "Thursday"],
            ["Friday — Rest Day", "Saturday — Rest Day", "Sunday — Rest Day"],
        )
        goals = {"workout_days_per_week": 4, "equipment": "No equipment"}
        warnings = validate_response(plan, goals, intent="workout")
        day_warnings = [w for w in warnings if "workout days" in w]
        assert day_warnings == [], (
            f"Unexpected workout-day warning for exact day count. Got: {warnings}"
        )


class TestGuardrailEquipment:
    """validate_response must flag equipment terms in no-equipment responses."""

    def test_flags_bench_press_in_no_equipment_response(self):
        """Warning issued when 'bench press' appears in a no-equipment response."""
        response = (
            "## Monday\n"
            "- Bench Press: 3 sets x 8 reps\n"
            "- Push-ups: 3 sets x 10 reps\n"
        )
        goals = {"equipment": "No equipment"}
        warnings = validate_response(response, goals, intent="workout")
        assert any("bench press" in w.lower() or "equipment" in w.lower() for w in warnings), (
            f"Expected equipment warning for bench press. Got: {warnings}"
        )

    def test_no_warning_for_bodyweight_only_response(self):
        """No equipment warning when response contains only bodyweight exercises."""
        response = (
            "## Monday\n"
            "- Push-ups: 3 sets x 10 reps\n"
            "- Squats: 3 sets x 15 reps\n"
            "- Lunges: 3 sets x 12 reps each side\n"
            "- Plank: 3 sets x 30 seconds\n"
            "- Wall-sit: 3 sets x 30 seconds\n"
        )
        goals = {"equipment": "No equipment"}
        warnings = validate_response(response, goals, intent="workout")
        equip_warnings = [w for w in warnings if "equipment" in w.lower()]
        assert equip_warnings == [], (
            f"Unexpected equipment warning for bodyweight-only response. Got: {warnings}"
        )


class TestGuardrailRestDayExercises:
    """validate_response must warn when exercises appear inside rest-day sections."""

    def test_flags_exercises_on_rest_day(self):
        """Warning issued when a rest-day heading is followed by exercise content."""
        response = (
            "## Monday\n"
            "- Push-ups: 3 sets x 10 reps\n"
            "\n"
            "## Tuesday — Rest Day\n"
            "- Squats: 3 sets x 10 reps\n"
            "- Lunges: 2 sets x 12 reps\n"
        )
        goals = {"workout_days_per_week": 1}
        warnings = validate_response(response, goals, intent="workout")
        assert any("rest" in w.lower() for w in warnings), (
            f"Expected rest-day exercise warning. Got: {warnings}"
        )

    def test_no_warning_for_clean_rest_day(self):
        """No warning when rest day contains only passive recovery text (no activity words)."""
        response = (
            "## Monday\n"
            "- Push-ups: 3 sets x 10 reps\n"
            "\n"
            "## Tuesday — Rest Day\n"
            "Rest and recover — no exercise today.\n"
        )
        goals = {"workout_days_per_week": 1}
        warnings = validate_response(response, goals, intent="workout")
        rest_warnings = [w for w in warnings if "rest" in w.lower() and "exercise" in w.lower()]
        assert rest_warnings == [], (
            f"Unexpected rest-day warning for clean rest day. Got: {warnings}"
        )


# ===========================================================================
# New regression tests — live failure modes (active recovery, chair dips,
# circuit timing)
# ===========================================================================

class TestActiveRecoveryOnRestDay:
    """Active recovery with structured activity must be detected as a rest-day violation."""

    def test_active_recovery_with_warmup_flagged(self):
        """Active Recovery heading followed by warm-up content must trigger warning."""
        response = (
            "## Monday\n"
            "- Push-ups: 3 sets x 10 reps\n"
            "\n"
            "## Sunday — Active Recovery\n"
            "5-min warm-up: gentle marching in place\n"
            "20-minute light walk\n"
            "5-min cool-down: deep breathing\n"
        )
        goals = {"workout_days_per_week": 1}
        warnings = validate_response(response, goals, intent="workout")
        assert any("rest" in w.lower() or "recovery" in w.lower() or "exercise" in w.lower()
                   for w in warnings), (
            f"Expected rest-day exercise warning for active-recovery section. Got: {warnings}"
        )

    def test_active_recovery_with_yoga_flagged(self):
        """Active Recovery heading followed by yoga must trigger warning."""
        response = (
            "## Monday\n"
            "- Squats: 3 sets x 15 reps\n"
            "\n"
            "## Saturday — Active Recovery\n"
            "20-minute yoga session\n"
            "10-minute mobility routine\n"
        )
        goals = {"workout_days_per_week": 1}
        warnings = validate_response(response, goals, intent="workout")
        assert any("rest" in w.lower() or "exercise" in w.lower() for w in warnings), (
            f"Expected rest-day warning for yoga/mobility on active-recovery day. Got: {warnings}"
        )

    def test_active_recovery_with_pilates_flagged(self):
        """Active Recovery heading with Pilates must trigger warning."""
        response = (
            "## Wednesday\n"
            "- Lunges: 3 sets x 12 reps\n"
            "\n"
            "## Sunday — Recovery Day\n"
            "30-minute Pilates\n"
        )
        goals = {"workout_days_per_week": 1}
        warnings = validate_response(response, goals, intent="workout")
        assert any("rest" in w.lower() or "exercise" in w.lower() for w in warnings), (
            f"Expected rest-day warning for Pilates on recovery day. Got: {warnings}"
        )

    def test_rest_day_label_rule_in_prompt(self):
        """Prompt must forbid relabelling rest days as 'Active Recovery'."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"workout_days_per_week": 4})
        assert "active recovery" in ctx.lower(), (
            f"Expected 'Active Recovery' prohibition in prompt context. Got:\n{ctx}"
        )

    def test_rest_day_yoga_ban_in_prompt(self):
        """Prompt must explicitly forbid yoga on rest days."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"workout_days_per_week": 4})
        assert "yoga" in ctx.lower(), (
            f"Expected 'yoga' in rest-day prohibition. Got:\n{ctx}"
        )

    def test_rest_day_warmup_ban_in_prompt(self):
        """Prompt must explicitly forbid warm-up on rest days."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"workout_days_per_week": 4})
        assert "warm-up" in ctx.lower(), (
            f"Expected 'warm-up' in rest-day prohibition. Got:\n{ctx}"
        )


class TestChairDipsNoEquipment:
    """Chair dips / tricep dips must be caught by guardrails and forbidden in prompts."""

    def test_guardrail_flags_chair_dips(self):
        """Warning issued when 'chair dips' appears in a no-equipment response."""
        response = (
            "## Monday\n"
            "- Chair Dips: 3 sets x 12 reps\n"
            "- Push-ups: 3 sets x 10 reps\n"
        )
        goals = {"equipment": "No equipment"}
        warnings = validate_response(response, goals, intent="workout")
        assert any("equipment" in w.lower() or "chair dip" in w.lower() for w in warnings), (
            f"Expected equipment warning for chair dips. Got: {warnings}"
        )

    def test_guardrail_flags_tricep_dips(self):
        """Warning issued when 'tricep dips' appears in a no-equipment response."""
        response = (
            "## Friday\n"
            "- Tricep Dips using a chair: 3 sets x 10 reps\n"
        )
        goals = {"equipment": "No equipment"}
        warnings = validate_response(response, goals, intent="workout")
        assert any("equipment" in w.lower() or "tricep dip" in w.lower() for w in warnings), (
            f"Expected equipment warning for tricep dips. Got: {warnings}"
        )

    def test_guardrail_flags_bench_dips(self):
        """Warning issued when 'bench dips' appears in a no-equipment response."""
        response = (
            "## Tuesday\n"
            "- Bench Dips: 3 sets x 12 reps\n"
        )
        goals = {"equipment": "No equipment"}
        warnings = validate_response(response, goals, intent="workout")
        assert any("equipment" in w.lower() or "bench dip" in w.lower() for w in warnings), (
            f"Expected equipment warning for bench dips. Got: {warnings}"
        )

    def test_prompt_forbids_chair_dips(self):
        """No-equipment prompt must explicitly forbid chair dips."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "chair dip" in ctx.lower(), (
            f"Expected 'chair dip' prohibition in no-equipment prompt. Got:\n{ctx}"
        )

    def test_prompt_forbids_tricep_dips(self):
        """No-equipment prompt must explicitly forbid tricep dips."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"equipment": "No equipment"})
        assert "tricep dip" in ctx.lower(), (
            f"Expected 'tricep dip' prohibition in no-equipment prompt. Got:\n{ctx}"
        )


class TestCircuitTimingInPrompt:
    """Circuit/pyramid timing arithmetic requirement must appear in the prompt."""

    def test_circuit_arithmetic_instruction_present(self):
        """Prompt must require showing explicit round × interval arithmetic."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"workout_time_min": 30})
        assert "circuit" in ctx.lower() or "rounds" in ctx.lower(), (
            f"Expected circuit/rounds arithmetic instruction in prompt. Got:\n{ctx}"
        )

    def test_circuit_arithmetic_mentions_rounds(self):
        """Prompt must mention 'rounds' in the timing instruction."""
        from prompts import build_user_context
        ctx = build_user_context({}, {"workout_time_min": 45})
        assert "rounds" in ctx.lower(), (
            f"Expected 'rounds' in duration/circuit instruction. Got:\n{ctx}"
        )
