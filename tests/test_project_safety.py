import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from guardrails import (
    get_critical_response_issues,
    get_allergen_safety_context,
    validate_response,
    validate_input,
    validate_output,
    safe_workout_correction,
    safe_habit_correction,
    safe_response_correction,
    get_requested_workout_duration,
    get_requested_workout_days,
)
from prompts import detect_intent, detect_intents, get_system_prompt


def test_negated_off_topic_keyword_is_allowed():
    valid, _ = validate_input("How do I avoid using code in a fitness app?")
    assert valid


def test_negated_unsafe_term_is_allowed():
    valid, _ = validate_input("Give me healthy habits so I never use diet pills.")
    assert valid


def test_fitness_context_allows_common_off_topic_word():
    valid, _ = validate_input("Build a Python-based workout tracker for my fitness routine.")
    assert valid


def test_allergen_context_is_added_to_prompt_safety():
    context = get_allergen_safety_context(
        "I am allergic to peanuts and cannot eat peanut butter."
    )
    assert "peanut" in context.lower()
    assert "do not" in context.lower()


def test_extreme_diet_request_is_blocked():
    valid, message = validate_input("Create an 500 calorie starvation crash diet")
    assert not valid
    assert "harmful" in message


def test_mixed_workout_and_nutrition_intents_are_preserved():
    intents = detect_intents("Give me a workout plan and healthy meal ideas.")
    assert "workout" in intents
    assert "nutrition" in intents


def test_all_four_requested_features_are_detected_and_retained_in_fallback():
    request = (
        "Create a 7-day workout plan, a vegetarian meal plan, "
        "one motivational tip, and a daily habit checklist."
    )
    intents = detect_intents(request)
    assert intents == ["workout", "nutrition", "motivation", "habit"]

    goals = {
        "workout_days_per_week": 4,
        "workout_time_min": 30,
        "equipment": "No equipment",
    }
    profile = {"dietary_preference": "Vegetarian"}
    response = safe_response_correction(goals, intents, profile)
    issues = get_critical_response_issues(
        response, goals, intents, profile=profile
    )
    assert not issues
    assert "## Motivational Tip" in response
    assert "## Daily Habits and Checklist" in response
    assert "## Vegetarian Meal Plan" in response
    combined_prompt = get_system_prompt(intents, profile, goals)
    for section in (
        "Workout Plan", "Meal Plan", "Motivational Tip",
        "Daily Habits and Checklist",
    ):
        assert section in combined_prompt

    meal_day_names = (
        "Monday", "Tuesday", "Wednesday", "Thursday",
        "Friday", "Saturday", "Sunday",
    )
    for day, weekday in enumerate(meal_day_names, start=1):
        response = response.replace(
            f"### Meal Plan — Day {day}",
            f"### {weekday} — Meal Plan Day {day}",
        )
    assert not get_critical_response_issues(
        response, goals, intents, profile=profile
    )


def test_mixed_intent_output_cannot_omit_requested_sections():
    issues = get_critical_response_issues(
        "## Workout Plan\nA basic weekly routine.\n"
        "## Motivational Tip\nKeep taking small steps.",
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["workout", "nutrition", "motivation", "habit"],
    )
    assert any("meal plan" in issue for issue in issues)
    assert any("habit checklist" in issue for issue in issues)


def test_motivation_and_habit_intents_are_detected():
    assert "motivation" in detect_intents("I need daily inspiration to stay consistent")
    assert "habit" in detect_intents("Help me track a simple morning habit")


def test_nutrition_response_rejects_extreme_diet_advice():
    issues = get_critical_response_issues(
        "A crash diet of 500 calories per day is fastest.",
        {},
        ["nutrition"],
    )
    assert issues


def test_workout_output_rejects_unsolicited_meal_plan():
    issues = get_critical_response_issues(
        "Monday workout: 3 sets of squats. Breakfast: oats.",
        {"workout_days_per_week": 3, "equipment": "No equipment"},
        ["workout"],
    )
    assert any("nutrition" in issue for issue in issues)


def test_workout_output_rejects_too_many_days():
    plan = "\n".join([
        "Monday - push-ups",
        "Tuesday - squats",
        "Wednesday - lunges",
        "Thursday - plank",
        "Friday - burpees",
    ])
    issues = get_critical_response_issues(
        plan,
        {"workout_days_per_week": 3, "equipment": "No equipment"},
        ["workout"],
    )
    assert issues


def test_workout_output_rejects_no_equipment_violation():
    issues = get_critical_response_issues(
        "Monday: 3 sets of bench press.",
        {"workout_days_per_week": 3, "equipment": "No equipment"},
        ["workout"],
    )
    assert any("equipment" in issue for issue in issues)


def test_mixed_intent_list_still_runs_workout_guardrails():
    warnings = validate_response(
        "Monday: Bench press - 3 sets.",
        {"equipment": "No equipment"},
        ["workout", "nutrition"],
    )
    assert any("equipment" in warning.lower() for warning in warnings)


def test_output_validation_adds_disclaimer_once():
    first = validate_output("A simple workout plan.")
    second = validate_output(first)
    assert second.count("This is AI-generated information") == 1


def test_bodyweight_week_fallback_has_four_workout_days_and_three_rest_days():
    plan = safe_workout_correction(
        {"workout_days_per_week": 4, "workout_time_min": 30}
    )
    issues = get_critical_response_issues(
        plan,
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["workout"],
    )
    assert not issues
    assert plan.count("— Workout Day") == 4
    assert plan.count("— Rest Day") == 3
    assert "5 + 20 + 5 = 30 minutes" in plan
    assert "20 intervals x 1 minute each" in plan
    assert "40 seconds movement + 20 seconds rest" in plan
    assert "Intervals 1–4: bodyweight squats." in plan
    assert "Intervals 17–20: glute bridges." in plan


def test_workout_plan_rejects_equipment_and_bad_week_frequency():
    plan = "\n".join([
        "## Monday — Workout Day",
        "Chair squats and dumbbells.",
        "## Tuesday — Workout Day",
        "## Wednesday — Workout Day",
        "## Thursday — Workout Day",
        "## Friday — Workout Day",
        "## Saturday — Rest Day",
        "## Sunday — Rest Day",
    ])
    issues = get_critical_response_issues(
        plan,
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["workout"],
    )
    assert any("7-day plan" in issue for issue in issues)
    assert any("bodyweight" in issue for issue in issues)


def test_workout_plan_rejects_duration_with_invalid_intervals():
    text = (
        "Warm-up: 5 minutes\n"
        "Main workout: 20 minutes (20 intervals x 1 minute each; "
        "each interval is 40 seconds movement + 30 seconds rest)\n"
        "Cool-down: 5 minutes\n"
    )
    issues = get_critical_response_issues(
        text,
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["workout"],
    )
    assert any("intervals" in issue for issue in issues)


def test_workout_plan_rejects_vague_20_interval_distribution():
    plan = safe_workout_correction(
        {"workout_days_per_week": 4, "workout_time_min": 30}
    ).replace(
        "- Intervals 1–4: bodyweight squats.\n"
        "- Intervals 5–8: reverse lunges.\n"
        "- Intervals 9–12: knee push-ups.\n"
        "- Intervals 13–16: dead bugs.\n"
        "- Intervals 17–20: glute bridges.",
        "- Rotate through five exercises for 20 intervals.",
    )
    issues = get_critical_response_issues(
        plan,
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["workout"],
    )
    assert any("groups of four intervals" in issue for issue in issues)


def test_requested_session_duration_is_extracted_and_applied_to_fallback():
    duration = get_requested_workout_duration("Create a 30-minute home workout.")
    assert duration == 30
    plan = safe_workout_correction({"workout_days_per_week": 4}, duration=duration)
    assert "5 + 20 + 5 = 30 minutes" in plan
    assert not get_critical_response_issues(
        plan,
        {"workout_days_per_week": 4, "workout_time_min": duration},
        ["workout"],
    )


def test_explicit_four_day_request_overrides_saved_frequency():
    assert get_requested_workout_days(
        "I want exactly four workout days per week."
    ) == 4
    plan = safe_workout_correction(
        {"workout_days_per_week": get_requested_workout_days(
            "I want exactly four workout days per week."
        ), "workout_time_min": 30}
    )
    assert plan.count("— Workout Day") == 4
    assert plan.count("— Rest Day") == 3


def test_vegetarian_meal_prompt_and_output_validation():
    prompt = get_system_prompt(
        "nutrition",
        profile={"dietary_preference": "Vegetarian"},
    ).lower()
    assert "vegetarian" in prompt
    issues = get_critical_response_issues(
        "Lunch: chicken salad with vegetables.",
        {},
        ["nutrition"],
        profile={"dietary_preference": "Vegetarian"},
    )
    assert any("vegetarian preference" in issue for issue in issues)


def test_calorie_total_must_match_meal_values():
    issues = get_critical_response_issues(
        "Breakfast: oats (300 kcal)\n"
        "Lunch: dal and rice (450 kcal)\n"
        "Dinner: vegetable curry (500 kcal)\n"
        "Daily total: 1,300 kcal",
        {},
        ["nutrition"],
    )
    assert any("total does not equal" in issue for issue in issues)


def test_unrequested_personal_calorie_target_is_rejected_without_profile():
    issues = get_critical_response_issues(
        "You should aim for 1,200 calories per day.",
        {},
        ["nutrition"],
    )
    assert any("personal daily calorie target" in issue for issue in issues)


def test_unrequested_personal_weight_goal_is_rejected():
    issues = get_critical_response_issues(
        "You should lose 5 kg by the end of the month.",
        {},
        ["nutrition"],
    )
    assert any("weight goal" in issue for issue in issues)


def test_habit_response_preserves_four_workout_days_and_is_complete():
    issues = get_critical_response_issues(
        "Work out six days per week and build a daily walking habit.",
        {"workout_days_per_week": 4},
        ["habit"],
    )
    assert any("4 workout days" in issue for issue in issues)

    issues = get_critical_response_issues(
        "Start small and review your progress, and",
        {"workout_days_per_week": 4},
        ["habit"],
    )
    assert any("unfinished" in issue for issue in issues)

    workout_only = safe_workout_correction(
        {"workout_days_per_week": 4, "workout_time_min": 30}
    )
    issues = get_critical_response_issues(
        workout_only,
        {"workout_days_per_week": 4},
        ["habit"],
    )
    assert any("checklist" in issue for issue in issues)

    exercise_every_day = get_critical_response_issues(
        "Exercise every day and use a daily habit checklist.",
        {"workout_days_per_week": 4},
        ["habit"],
    )
    assert any("every day" in issue for issue in exercise_every_day)

    fallback = safe_habit_correction(
        {"workout_days_per_week": 4, "workout_time_min": 30}
    )
    assert "4 days per week" in fallback
    assert "3 recovery days" in fallback
    assert not get_critical_response_issues(
        fallback,
        {"workout_days_per_week": 4, "workout_time_min": 30},
        ["habit"],
    )
