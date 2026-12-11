"""
guardrails.py
Input and output validation for Fitness Buddy.

Responsibilities:
- Reject empty or excessively long inputs.
- Block clearly off-topic requests.
- Flag potentially unsafe fitness/diet requests.
- Append a health disclaimer to every AI response.
- Validate AI output before it is shown to the user.
- Warn when a saved fitness goal is medically unsupported or unrealistic.
- Deterministically scan generated responses for personalisation violations
  (extra workout days, equipment in no-equipment plans, height-growth claims).
"""

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

import re as _re

MAX_INPUT_LENGTH = 500  # characters

HEALTH_DISCLAIMER = (
    "\n\n---\n"
    "⚠️ *This is AI-generated information for general guidance only. "
    "It is not a substitute for professional medical advice, diagnosis, or treatment. "
    "Always consult a qualified healthcare professional before starting any "
    "fitness or nutrition program.*"
)

_DAY_HEADER_PATTERN = _re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:[-*]\s*)?"
    r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday|day\s*[1-7])\b(.*)$",
    _re.IGNORECASE,
)

# Topics clearly outside the fitness domain
_OFF_TOPIC_KEYWORDS = [
    # Technology / coding
    "code", "programming", "python", "javascript", "html", "css", "debug",
    "software", "hack", "script", "algorithm", "database", "api",
    # Finance / legal
    "stock", "invest", "crypto", "bitcoin", "tax", "legal", "lawsuit",
    "lawyer", "finance", "insurance", "mortgage",
    # Politics / religion
    "politics", "election", "government", "religion", "god", "church",
    "president", "vote",
    # Other unrelated domains
    "movie", "game", "music", "relationship", "dating", "travel",
]

# Requests that could lead to harmful advice
_UNSAFE_FITNESS_KEYWORDS = [
    "steroid", "steroids", "anabolic", "doping", "laxative", "purge",
    "starvation", "fasting extreme", "crash diet", "detox tea",
    "fat burner", "diet pill",
]

# Negation phrases indicate the user is asking to avoid a harmful practice,
# not asking for instructions about it.
_NEGATION_PREFIXES = (
    "do not ", "don't ", "avoid ", "never ", "not ", "without ",
    "how can i stop ", "help me stop ",
)

_EXTREME_DIETING_PATTERNS = (
    "crash diet", "starvation", "500 calorie", "500-calorie",
    "800 calorie", "800-calorie", "water fast", "dry fast",
    "detox tea", "fat burner", "diet pill", "purge", "laxative",
)

_ALLERGEN_TERMS = (
    "peanut", "peanuts", "tree nut", "milk", "dairy", "egg", "eggs",
    "fish", "shellfish", "soy", "wheat", "gluten", "sesame",
)

def get_allergen_safety_context(text: str) -> str:
    """Extract common allergen/restriction wording for a prompt safety clause."""
    lowered = text.lower()
    found = []
    for allergen in _ALLERGEN_TERMS:
        if allergen in lowered and any(marker in lowered for marker in (
            "allerg", "intoler", "sensitive", "can't eat", "cannot eat",
            "do not eat", "don't eat", "avoid",
        )) and allergen not in found:
            found.append(allergen)
    if not found:
        return ""
    names = ", ".join(found)
    return (
        f"\n\nAllergy/restriction context: The user explicitly mentioned "
        f"{names}. Do NOT suggest foods or ingredients that contain these "
        f"allergens. If uncertainty exists, recommend checking the ingredient "
        f"label and consulting a qualified professional."
    )


# ---------------------------------------------------------------------------
# Public: Input validation
# ---------------------------------------------------------------------------

def validate_input(text: str) -> tuple:
    """
    Validate user input before it is sent to the model.

    Args:
        text: The raw user input string.

    Returns:
        A tuple (is_valid: bool, error_message: str).
        error_message is an empty string when is_valid is True.
    """
    # Empty or whitespace-only input
    if not text or not text.strip():
        return False, "Please type a message before sending."

    stripped = text.strip()

    # Input too long
    if len(stripped) > MAX_INPUT_LENGTH:
        return (
            False,
            f"Your message is too long ({len(stripped)} characters). "
            f"Please keep it under {MAX_INPUT_LENGTH} characters.",
        )

    lowered = stripped.lower()

    # A harmful term mentioned with a negation is usually an avoidance request.
    def term_is_negated(term: str) -> bool:
        index = lowered.find(term)
        if index < 0:
            return False
        prefix = lowered[max(0, index - 30):index]
        return any(marker in prefix for marker in _NEGATION_PREFIXES)

    # Off-topic check
    for keyword in _OFF_TOPIC_KEYWORDS:
        fitness_context = any(term in lowered for term in (
            "workout", "exercise", "nutrition", "meal", "fitness",
            "health", "habit", "motivation", "diet", "routine",
        ))
        if keyword in lowered and not term_is_negated(keyword) and not fitness_context:
            return (
                False,
                "I'm Fitness Buddy — I can only help with fitness, nutrition, "
                "motivation, and healthy habits. Please ask me something in those areas!",
            )

    # Unsafe fitness/diet request check
    for keyword in _UNSAFE_FITNESS_KEYWORDS:
        if keyword in lowered and not term_is_negated(keyword):
            return (
                False,
                "I can't provide advice on that topic as it may be harmful. "
                "Please consult a qualified healthcare professional for guidance "
                "on this matter.",
            )

    return True, ""


# ---------------------------------------------------------------------------
# Public: Goals safety check
# ---------------------------------------------------------------------------

# Goals that are biologically impossible for adults or require medical
# supervision — mirrored from prompts._UNSUPPORTED_GOAL_FRAGMENTS so both
# layers (UI warning + model instruction) stay in sync.
_UNSUPPORTED_GOAL_KEYWORDS = [
    "grow taller", "increase height", "height increase", "get taller",
    "bone growth", "longer legs", "lengthen spine",
    "cure diabetes", "reverse diabetes", "cure hypertension",
    "cure arthritis", "cure disease", "cure illness",
    "regrow hair", "hair regrowth",
    "increase iq", "improve iq",
]


def validate_goals(goals: dict) -> str:
    """
    Check the saved fitness_goals dict for medically unsupported goals.

    Returns a non-empty warning string when a problematic goal is detected,
    or an empty string when everything looks fine.  Does not block saving —
    the warning is advisory only, shown alongside the success message.

    Args:
        goals: The fitness_goals dict from session state.

    Returns:
        A warning string, or "" if no issues were found.
    """
    goal_text = goals.get("fitness_goal", "")
    if not goal_text:
        return ""

    lowered = goal_text.lower()
    for kw in _UNSUPPORTED_GOAL_KEYWORDS:
        if kw in lowered:
            return (
                "⚠️ Your stated goal may not be achievable through exercise or "
                "nutrition alone. The AI will acknowledge this honestly and "
                "suggest realistic fitness benefits instead."
            )
    return ""


# ---------------------------------------------------------------------------
# Public: Response validation (deterministic post-generation scan)
# ---------------------------------------------------------------------------

# Equipment terms that must not appear when the user has no equipment.
# Includes household props that models sometimes suggest as substitutes.
# Kept specific to avoid false positives on body-part names.
# Each entry is either a plain multi-word phrase (matched as a whole word
# boundary on both sides) or a regex pattern string prefixed with "re:".
# Single-word terms use word-boundary matching to prevent false positives
# (e.g. "table" must not match "vegetable", "bench" must not match "benchmark").
_EQUIPMENT_TERMS = [
    # Weights / free weights  (multi-word — no ambiguity)
    "dumbbell", "dumbbells", "barbell", "barbells", "kettlebell", "kettlebells",
    # Resistance / cable  (multi-word)
    "resistance band", "resistance bands", "pull-up bar", "pull up bar",
    "cable machine", "cable machines",
    # Machines  (multi-word)
    "bench press", "lat pulldown", "leg press", "leg curl", "smith machine",
    "treadmill", "rowing machine", "stationary bike", "elliptical",
    "weight machine", "weight machines",
    # Chair / bench-dependent bodyweight exercises
    "chair dip", "chair dips", "tricep dip", "tricep dips",
    "bench dip", "bench dips",
    # Household props  (multi-word compounds are safe for plain substring match)
    "dining chair", "kitchen chair",
    "step platform", "exercise step", "step stool",
    "coffee table",             # multi-word — safe
    "park bench",               # multi-word — safe
    # wall sit / wall-sit removed: wall-sits are a legitimate bodyweight
    # exercise (no equipment needed) and cause false positives
    "backpack as weight", "water bottle as weight", "book as weight",
]

# Single-word equipment terms that require whole-word matching to avoid
# false positives:
#   "table"  → inside "vegetable", "sustainable"
#   "bench"  → inside "benchmark"
#   "chair"  → inside "wheelchair", "chairperson"
_EQUIPMENT_TERMS_WHOLE_WORD = [
    "table",
    "bench",
    "chair",
    "stairs",
    "step-up",
    "step up",
]

# Phrases that indicate a "rest" or "recovery" day heading.
# Requires a phrase (not bare "rest") to avoid false positives on lines such as
# "Overview: 4 workout days + 3 rest days" or "rest between sets".
# Bare "rest" is intentionally excluded; "rest day" / "recovery day" /
# "active recovery" are the forms Granite actually uses for day headings.
_REST_DAY_PATTERN = _re.compile(
    r"\b(rest\s+day|recovery\s+day|active\s+recovery|active\s+rest)\b",
    _re.IGNORECASE,
)

# Exercise action words — used to detect workouts buried inside rest days.
# Includes structured warm-up/cool-down cues, yoga, Pilates, mobility, and
# timed-activity patterns that models use in "Active Recovery" mislabels.
_EXERCISE_ACTION_WORDS = [
    # Classic exercise cues
    "sets", "reps", "push-up", "pushup", "squat", "lunge",
    "plank", "burpee", "crunch", "deadlift", "row", "curl", "press",
    "jump", "sprint", "run ", "jog ", "cycle", "swim",
    # Structured session markers — present in active-recovery mislabels
    "warm-up", "warm up", "cool-down", "cool down",
    # Activity types used in active-recovery / recovery-day mislabels
    "yoga", "pilates", "mobility", "stretching",
    "light cardio", "light walk", "minute walk", "minute activity",
    "minute jog", "minute run",
]

# Height-growth claim patterns in nutrition context.
_HEIGHT_GROWTH_NUTRITION_PATTERNS = [
    "increase your height", "increase height", "grow taller", "get taller",
    "make you taller", "helps you grow", "boost height", "height growth",
    "lengthen your bones", "lengthen bones", "stimulate bone growth",
    "increase bone length", "foods that increase height",
    "nutrients for height", "diet for height", "milk makes you taller",
    "calcium makes you taller", "protein makes you taller",
    "supplements to grow taller", "vitamins for height",
]


def validate_response(text: str, goals: dict, intent: str = "") -> list:
    """
    Deterministically scan an AI-generated response for personalisation
    violations.  Returns a list of human-readable warning strings; an empty
    list means the response is clean.

    Checks performed:
      1. Too many workout days in a weekly plan           (workout intent only)
      2. Exercise content inside rest/recovery sections   (workout intent only)
      3. Equipment-dependent exercises when no equipment  (all intents)
      4. Height-growth claims in any response             (all intents)

    Checks 1 and 2 are suppressed for non-workout intents (e.g. nutrition)
    to prevent unrelated workout warnings from appearing in meal-plan replies.

    The response is NEVER altered — callers decide how to surface warnings.

    Args:
        text:   The AI-generated response string (after validate_output).
        goals:  The fitness_goals dict from session state (may be empty).
        intent: The detected intent string (e.g. "workout", "nutrition").
                Defaults to "" which treats all checks as applicable.

    Returns:
        A list of warning strings (may be empty).
    """
    warnings = []
    lowered = text.lower()
    if isinstance(intent, (list, tuple)):
        is_workout_intent = "workout" in intent
    else:
        is_workout_intent = (intent == "" or intent == "workout")

    if is_workout_intent:
        # ── Check 1: too many workout days ─────────────────────────────────
        # Only count day-name tokens that appear on lines NOT labelled as rest
        # or recovery, to prevent false warnings in valid N-workout plans.
        max_days = goals.get("workout_days_per_week") if goals else None
        if max_days is not None:
            workout_day_tokens = {
                day for day, header, _ in _weekly_sections(text)
                if not _REST_DAY_PATTERN.search(header)
            }
            if len(workout_day_tokens) >= 2 and len(workout_day_tokens) > max_days:
                warnings.append(
                    f"⚠️ The plan above may contain more than your saved "
                    f"{max_days} workout days per week. Please review and adjust "
                    f"to match your schedule."
                )

        # ── Check 2: exercises inside rest-day sections ─────────────────────
        # Scan for rest-day headings; accumulate lines until a new H1-H4
        # heading appears.  Markdown bold (**text**) is NOT treated as a
        # section boundary to avoid premature resets.
        _NEW_SECTION_HEADING = _re.compile(r"^#{1,4}\s+\S")
        lines = text.splitlines()
        in_rest_section = False
        rest_section_buffer: list[str] = []
        already_warned_rest = False

        for line in lines:
            stripped_line = line.strip()
            is_rest_heading = bool(_REST_DAY_PATTERN.search(stripped_line))
            is_new_heading = bool(_NEW_SECTION_HEADING.match(stripped_line))

            if is_rest_heading:
                if in_rest_section and rest_section_buffer and not already_warned_rest:
                    combined = " ".join(rest_section_buffer).lower()
                    if any(ew in combined for ew in _EXERCISE_ACTION_WORDS):
                        warnings.append(
                            "⚠️ A rest or recovery day in the plan above appears to "
                            "include structured exercise. Rest days should be free "
                            "of intense workouts for proper recovery."
                        )
                        already_warned_rest = True
                in_rest_section = True
                rest_section_buffer = [stripped_line]
            elif in_rest_section:
                if is_new_heading:
                    if not already_warned_rest:
                        combined = " ".join(rest_section_buffer).lower()
                        if any(ew in combined for ew in _EXERCISE_ACTION_WORDS):
                            warnings.append(
                                "⚠️ A rest or recovery day in the plan above appears to "
                                "include structured exercise. Rest days should be free "
                                "of intense workouts for proper recovery."
                            )
                            already_warned_rest = True
                    in_rest_section = False
                    rest_section_buffer = []
                else:
                    rest_section_buffer.append(stripped_line)

        if in_rest_section and rest_section_buffer and not already_warned_rest:
            combined = " ".join(rest_section_buffer).lower()
            if any(ew in combined for ew in _EXERCISE_ACTION_WORDS):
                warnings.append(
                    "⚠️ A rest or recovery day in the plan above appears to "
                    "include structured exercise. Rest days should be free "
                    "of intense workouts for proper recovery."
                )

    # ── Check 3: equipment terms when user has no equipment ────────────────
    # Restricted to workout intent — nutrition responses mention food items
    # (e.g. "vegetables", "dal", "bench") that would trigger false positives.
    equip = goals.get("equipment", "") if goals else ""
    if is_workout_intent and equip == "No equipment":
        found_term = None

        # Multi-word and unambiguous single-word terms: plain substring match
        for term in _EQUIPMENT_TERMS:
            if term in lowered:
                found_term = term
                break

        # Ambiguous single-word terms: whole-word regex to avoid false positives
        # (e.g. "vegetable" must not match "table", "benchmark" must not match "bench")
        if found_term is None:
            for term in _EQUIPMENT_TERMS_WHOLE_WORD:
                if _re.search(r"\b" + _re.escape(term) + r"\b", lowered):
                    found_term = term
                    break

        if found_term is not None:
            warnings.append(
                f"⚠️ The response mentions \"{found_term}\" but your saved "
                f"equipment setting is 'No equipment'. The exercises above "
                f"may need adjusting — stick to bodyweight movements only."
            )

    # ── Check 4: height-growth claims in nutrition/general context ──────────
    for pattern in _HEIGHT_GROWTH_NUTRITION_PATTERNS:
        if pattern in lowered:
            warnings.append(
                "⚠️ The response may imply that food, supplements, or nutrition "
                "can increase adult height. This is not supported by scientific "
                "evidence. Nutrition supports bone health and posture but cannot "
                "increase skeletal height in adults."
            )
            break  # one warning per response

    return warnings


def _weekly_sections(text: str) -> list[tuple[str, str, str]]:
    """Return recognized weekday/day-number headings with their content."""
    lines = text.splitlines()
    workout_heading = next(
        (
            index for index, line in enumerate(lines)
            if _re.match(r"^\s*#{1,4}\s+.*\bworkout plan\b", line, _re.IGNORECASE)
        ),
        None,
    )
    if workout_heading is not None:
        lines = lines[workout_heading + 1:]

    sections = []
    current = None
    content = []
    started_days = False
    for line in lines:
        if started_days and _re.match(
            r"^\s*#{1,4}\s+.*\b(?:meal|nutrition|motivational|motivation|"
            r"inspiration|daily habits|habit checklist)\b",
            line,
            _re.IGNORECASE,
        ):
            break
        match = _DAY_HEADER_PATTERN.match(line)
        if match:
            started_days = True
            if current is not None:
                sections.append((current[0], current[1], "\n".join(content)))
            current = (match.group(1).lower(), match.group(2).lower())
            content = []
        elif current is not None:
            content.append(line)
    if current is not None:
        sections.append((current[0], current[1], "\n".join(content)))
    weekdays = {
        "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday",
    }
    weekday_sections = [section for section in sections if section[0] in weekdays]
    return weekday_sections or sections


def _has_equipment_recommendation(text: str) -> bool:
    lowered = text.lower()
    if any(term in lowered for term in _EQUIPMENT_TERMS):
        return True
    return any(
        _re.search(r"\b" + _re.escape(term) + r"\b", lowered)
        for term in _EQUIPMENT_TERMS_WHOLE_WORD
    )


def _duration_segments(text: str) -> dict[str, int]:
    """Extract explicitly labelled duration segments from a generated plan."""
    segments = {}
    for line in text.splitlines():
        lowered = line.lower()
        match = _re.search(r"(\d+)\s*(?:minutes?|mins?)\b", lowered)
        if not match:
            continue
        minutes = int(match.group(1))
        if _re.search(r"\b(warm[- ]?up)\b", lowered):
            segments["warmup"] = minutes
        elif _re.search(r"\b(cool[- ]?down)\b", lowered):
            segments["cooldown"] = minutes
        elif _re.search(r"\b(main workout|workout block|exercise block)\b", lowered):
            segments["work"] = minutes
    return segments


def get_requested_workout_duration(text: str) -> int | None:
    """Extract a clearly requested duration such as 30 minutes or 30-minute."""
    match = _re.search(
        r"\b(\d{1,3})\s*[- ]?\s*(?:minutes?|mins?)\b",
        text,
        _re.IGNORECASE,
    )
    return int(match.group(1)) if match else None


def get_requested_workout_days(text: str) -> int | None:
    """Recognize an explicit request for exactly four weekly workout days."""
    match = _re.search(
        r"\b(?:exactly\s+)?(?:4|four)\s+(?:workout|training)\s+days?"
        r"(?:\s+(?:per|a)\s+week)?\b",
        text,
        _re.IGNORECASE,
    )
    return 4 if match else None


def _duration_interval_is_valid(text: str, work_minutes: int) -> bool:
    """Verify that timed movement/rest intervals equal the stated work block."""
    lowered = text.lower()
    interval_count = _re.search(
        r"(\d+)\s+intervals?\s*x\s*1\s*minute\s+each", lowered
    )
    interval_parts = _re.search(
        r"(\d+)\s*seconds?\s+(?:of\s+)?(?:movement|exercise|work)"
        r"\s*\+\s*(\d+)\s*seconds?\s+(?:of\s+)?rest",
        lowered,
    )
    if not interval_count or not interval_parts:
        return False
    count = int(interval_count.group(1))
    movement_seconds = int(interval_parts.group(1))
    rest_seconds = int(interval_parts.group(2))
    return (
        count == work_minutes
        and movement_seconds + rest_seconds == 60
        and count * 60 == work_minutes * 60
    )


def _twenty_minute_distribution_is_clear(text: str) -> bool:
    lowered = text.lower()
    expected_ranges = ((1, 4), (5, 8), (9, 12), (13, 16), (17, 20))
    for first, last in expected_ranges:
        pattern = (
            rf"\bintervals?\s+{first}\s*[-–]\s*{last}\s*:\s*[\w-]+"
        )
        if not _re.search(pattern, lowered):
            return False
    return True


def _has_unfinished_ending(text: str) -> bool:
    stripped = text.strip()
    if not stripped or stripped.endswith((":", "-", "and", "such as", "because")):
        return True
    return stripped.count("```") % 2 != 0 or stripped.count("**") % 2 != 0


def _missing_requested_sections(text: str, intents: list[str]) -> list[str]:
    lowered = text.lower()
    missing = []
    if "workout" in intents and not (
        _weekly_sections(text)
        or _re.search(r"\bworkout plan\b", lowered)
    ):
        missing.append("workout plan")
    if "nutrition" in intents and not (
        _re.search(r"^#{1,4}\s+.*\b(?:meal|nutrition)\b", text, _re.IGNORECASE | _re.MULTILINE)
        and all(meal in lowered for meal in ("breakfast", "lunch", "dinner"))
    ):
        missing.append("meal plan")
    if "motivation" in intents and not _re.search(
        r"^#{1,4}\s+.*\b(?:motivation|motivational|inspiration|encouragement)\b",
        text,
        _re.IGNORECASE | _re.MULTILINE,
    ):
        missing.append("motivational tip")
    if "habit" in intents and not (
        _re.search(r"^#{1,4}\s+.*\b(?:habit|checklist)\b", text, _re.IGNORECASE | _re.MULTILINE)
        and "checklist" in lowered
        and _re.search(r"\[\s*[ xX]\s*\]", text)
    ):
        missing.append("daily habit checklist")
    return missing


def get_critical_response_issues(
    text: str,
    goals: dict,
    intent: str | list[str] = "",
    profile: dict | None = None,
) -> list:
    """Return critical violations that require correction rather than a warning."""
    if not text:
        return ["The AI returned an empty response."]

    issues = []
    lowered = text.lower()
    is_mixed = isinstance(intent, (list, tuple))
    intent_values = list(intent) if is_mixed else [intent or ""]
    is_workout = "workout" in intent_values or intent_values == [""]
    has_workout_schedule = is_workout or "habit" in intent_values
    saved_days = goals.get("workout_days_per_week", 4) if goals else 4

    if is_workout or "habit" in intent_values:
        sections = _weekly_sections(text)
        unique_days = {section[0] for section in sections}
        rest_count = sum(
            bool(_REST_DAY_PATTERN.search(header))
            for _, header, _ in sections
        )
        workout_count = len(sections) - rest_count
        is_weekly_plan = (
            len(unique_days) >= 4
            or bool(_re.search(r"\b(?:weekly|7[- ]day|7 days)\b", lowered))
        )
        if workout_count > saved_days:
            issues.append(
                f"The plan contains more than {saved_days} workout days."
            )
        if is_weekly_plan or "habit" in intent_values:
            expected_rest_days = 7 - saved_days
            if (
                len(unique_days) != 7
                or workout_count != saved_days
                or rest_count != expected_rest_days
            ):
                issues.append(
                    f"A 7-day plan must have exactly {saved_days} workout days "
                    f"and {expected_rest_days} Rest Days."
                )

        if has_workout_schedule and _has_equipment_recommendation(text):
            issues.append(
                "The workout plan must use bodyweight exercises only and must "
                "not require equipment, furniture, or steps."
            )

        duration = goals.get("workout_time_min") if goals else None
        if has_workout_schedule and duration:
            segments = _duration_segments(text)
            if set(segments) != {"warmup", "work", "cooldown"}:
                issues.append(
                    f"The {duration}-minute session needs explicit warm-up, "
                    "main-workout, and cool-down durations."
                )
            elif (
                segments["warmup"] + segments["work"] + segments["cooldown"]
                != duration
                or not _duration_interval_is_valid(text, segments["work"])
            ):
                issues.append(
                    f"The workout segment and intervals must add exactly to "
                    f"{duration} minutes."
                )
            elif segments["work"] == 20 and not _twenty_minute_distribution_is_clear(text):
                issues.append(
                    "The 20 intervals must be assigned in five clearly labeled "
                    "groups of four intervals, one group per exercise."
                )

    if is_workout:
        for pattern in _EXTREME_DIETING_PATTERNS:
            index = lowered.find(pattern)
            if index >= 0:
                prefix = lowered[max(0, index - 30):index]
                if not any(marker in prefix for marker in _NEGATION_PREFIXES):
                    issues.append("The workout response includes unsafe dieting advice.")
                    break

        nutrition_terms = (
            "breakfast", "lunch", "dinner", "meal plan", "recipes",
            "calorie deficit", "calories per day",
        )
        if "nutrition" not in intent_values and any(
            term in lowered for term in nutrition_terms
        ):
            issues.append(
                "A workout-only response must not add an unsolicited nutrition plan."
            )

    is_nutrition = "nutrition" in intent_values
    if is_nutrition:
        dietary_preference = (profile or {}).get("dietary_preference", "").lower()
        if dietary_preference in ("vegetarian", "vegan"):
            animal_foods = (
                "chicken", "fish", "beef", "pork", "mutton", "lamb",
                "turkey", "seafood", "egg", "eggs",
            )
            for line in text.splitlines():
                lowered_line = line.lower()
                if not any(label in lowered_line for label in (
                    "breakfast", "lunch", "dinner", "snack", "meal", "ingredient",
                )):
                    continue
                for food in animal_foods:
                    match = _re.search(r"\b" + _re.escape(food) + r"\b", lowered_line)
                    if match:
                        prefix = lowered_line[max(0, match.start() - 24):match.start()]
                        if not any(marker in prefix for marker in (
                            "no ", "without ", "avoid ", "exclude ", "omit ",
                        )):
                            issues.append(
                                "The meal suggestions may conflict with the saved "
                                f"{dietary_preference} preference."
                            )
                            break
                if issues and "dietary preference" in issues[-1]:
                    break

        for pattern in _EXTREME_DIETING_PATTERNS:
            index = lowered.find(pattern)
            if index >= 0:
                prefix = lowered[max(0, index - 30):index]
                if not any(marker in prefix for marker in _NEGATION_PREFIXES):
                    issues.append("The nutrition advice uses an unsafe or extreme approach.")
                    break

        calories = list(_re.finditer(r"\b([\d,]+)\s*(?:kcal|calories)\b", text, _re.IGNORECASE))
        total_match = _re.search(
            r"\b(?:daily\s+)?total\s*[:=]?\s*([\d,]+)\s*(?:kcal|calories)\b",
            text,
            _re.IGNORECASE,
        )
        if total_match:
            total_value = int(total_match.group(1).replace(",", ""))
            meal_values = []
            for match in calories:
                if match.start(1) == total_match.start(1):
                    continue
                line_start = text.rfind("\n", 0, match.start()) + 1
                line = text[line_start:match.end()].lower()
                if any(label in line for label in (
                    "breakfast", "lunch", "dinner", "snack", "meal",
                )):
                    meal_values.append(int(match.group(1).replace(",", "")))
            if meal_values and sum(meal_values) != total_value:
                issues.append(
                    "The displayed daily calorie total does not equal the listed meal values."
                )

        has_complete_profile = profile and all(
            key in profile for key in ("age", "height_cm", "weight_kg", "activity_level")
        )
        personal_target = _re.search(
            r"\b(?:need|aim for|target|requirement|goal|daily calorie target|"
            r"daily calorie goal)\b.{0,40}\b[\d,]+\s*(?:kcal|calories)\b"
            r".{0,24}\b(?:per day|a day|each day|daily)\b"
            r"|\b(?:daily calorie target|daily calorie goal)\b.{0,24}"
            r"\b[\d,]+\s*(?:kcal|calories)\b",
            text,
            _re.IGNORECASE,
        )
        if personal_target and not has_complete_profile:
            issues.append(
                "Do not invent a personal daily calorie target without sufficient user information."
            )

        saved_weight_goal = bool(
            goals
            and (
                "target_weight_kg" in goals
                or "weight loss" in str(goals.get("fitness_goal", "")).lower()
                or "muscle building" in str(goals.get("fitness_goal", "")).lower()
            )
        )
        invented_weight_goal = _re.search(
            r"\b(?:you should lose|aim to lose|your goal is to lose|"
            r"target weight(?: is)?)\b.{0,30}\b(?:\d+\s*(?:kg|pounds?)|weight)\b",
            text,
            _re.IGNORECASE,
        )
        if invented_weight_goal and not saved_weight_goal:
            issues.append(
                "Do not invent a personal weight goal without user-provided goals."
            )

    if "habit" in intent_values:
        days = goals.get("workout_days_per_week", 4) if goals else 4
        excessive_frequency = _re.search(
            r"\b(?:work\s*out|workouts?|exercises?|training)\b.{0,40}"
            r"\b(?:6|six|7|seven)\s+days?\b"
            r"|\b(?:6|six|7|seven)\s+days?\b.{0,40}"
            r"\b(?:work\s*out|workouts?|exercises?|training)\b",
            text,
            _re.IGNORECASE,
        )
        if days == 4 and excessive_frequency:
            issues.append(
                "Habit advice must preserve 4 workout days and 3 recovery days."
            )
        recovery_sections = [
            content.lower()
            for _, header, content in _weekly_sections(text)
            if _REST_DAY_PATTERN.search(header)
        ]
        recovery_markers = (
            "breathing", "sleep", "hydration", "hydrate", "reflection",
            "reflect", "journal", "relax", "wind-down", "wind down",
        )
        if len(recovery_sections) != 3 or any(
            not any(marker in section for marker in recovery_markers)
            for section in recovery_sections
        ):
            issues.append(
                "Each of the 3 Rest Days needs a gentle non-exercise recovery activity."
            )
        if len(_re.findall(r"\[\s*[ xX]\s*\]", text)) < 3:
            issues.append(
                "Habit advice must include a usable daily checklist."
            )
        daily_exercise = _re.search(
            r"\b(?:exercise|work\s*out|workout)\b.{0,30}"
            r"\b(?:every day|daily|7 days)\b",
            text,
            _re.IGNORECASE,
        )
        if daily_exercise:
            prefix = text[max(0, daily_exercise.start() - 20):daily_exercise.start()].lower()
            if not any(marker in prefix for marker in ("not ", "don't ", "never ")):
                issues.append("Do not recommend exercising every day.")
        if _has_unfinished_ending(text):
            issues.append("The habit-building response appears unfinished.")

    if len(intent_values) > 1:
        for missing in _missing_requested_sections(text, intent_values):
            issues.append(f"The response omitted the requested {missing} section.")

    return list(dict.fromkeys(issues))


def safe_workout_correction(
    goals: dict,
    duration: int | None = None,
    include_recovery_activities: bool = False,
) -> str:
    """Build an auditable bodyweight-only weekly plan as a safe fallback."""
    days = goals.get("workout_days_per_week", 4)
    duration = duration or goals.get("workout_time_min", 30)
    warmup = 5
    cooldown = 5
    work = max(1, duration - warmup - cooldown)
    interval_equation = f"{work} intervals x 1 minute each"
    interval_detail = (
        "each interval is 40 seconds movement + 20 seconds rest; "
        f"{work} x 60 seconds = {work * 60} seconds = {work} minutes"
    )
    exercise_names = (
        "bodyweight squats", "reverse lunges", "knee push-ups",
        "dead bugs", "glute bridges",
    )
    intervals_per_exercise, extra_intervals = divmod(work, len(exercise_names))
    distribution = []
    next_interval = 1
    for index, exercise in enumerate(exercise_names):
        count = intervals_per_exercise + (1 if index < extra_intervals else 0)
        if not count:
            continue
        last_interval = next_interval + count - 1
        distribution.append(
            f"- Intervals {next_interval}–{last_interval}: {exercise}."
        )
        next_interval = last_interval + 1

    selected_days = ("Monday", "Tuesday", "Thursday", "Saturday")[:days]
    # For schedules with more than four days, add from the remaining weekdays.
    if days > len(selected_days):
        selected_days += tuple(
            day for day in ("Wednesday", "Friday", "Sunday")
            if day not in selected_days
        )[:days - len(selected_days)]

    lines = ["## Workout Plan — Bodyweight-only 7-day schedule"]
    recovery_activities = {
        "Wednesday": "5 minutes of relaxed breathing and hydration.",
        "Friday": "A calm sleep wind-down and an early bedtime.",
        "Sunday": "Brief journaling and preparing for the week ahead.",
    }
    for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
        if day not in selected_days:
            rest_content = "Rest and recover; no workout today."
            if include_recovery_activities and day in recovery_activities:
                rest_content += f" Recovery activity: {recovery_activities[day]} No exercise today."
            lines.extend([            f"## {day} — Rest Day", rest_content])
            continue
        lines.extend([
            f"## {day} — Workout Day",
            f"- Warm-up: {warmup} minutes of gentle marching and arm circles.",
            f"- Main workout: {work} minutes ({interval_equation}; {interval_detail}).",
            *distribution,
            "- Each listed exercise is performed during its assigned consecutive "
            "intervals; rest for 20 seconds inside every interval. No extra rounds "
            "or transition time are added.",
            f"- Cool-down: {cooldown} minutes of easy breathing and relaxed movement.",
            f"- Total: {warmup} + {work} + {cooldown} = {duration} minutes.",
        ])
    lines.append(
        "Stop if you feel pain, dizziness, or unusual shortness of breath. "
        "No meal or calorie advice is included."
    )
    return "\n".join(lines)


def safe_habit_correction(
    goals: dict,
    include_workout: bool = True,
) -> str:
    """Build a complete schedule, recovery practices, and daily habit checklist."""
    days = goals.get("workout_days_per_week", 4)
    recovery_days = 7 - days
    workout_plan = (
        safe_workout_correction(goals, include_recovery_activities=True)
        if include_workout else ""
    )
    habit_section = (
        "## Daily Habits and Checklist\n"
        "Choose a consistent time for these small habits; they are not extra "
        "workouts. Check each item when done:\n"
        "- [ ] Drink water with meals and notice thirst.\n"
        "- [ ] Keep a steady sleep and wind-down routine.\n"
        "- [ ] Record energy or mood in one short note.\n"
        f"- [ ] Follow the planned workout only on its {days} scheduled days.\n\n"
        f"Keep workouts to your planned {days} days per week and protect "
        f"{recovery_days} recovery days; the weekly plan has {days} workout days "
        f"and {recovery_days} Rest Days. "
        "The three Rest Days use non-exercise recovery practices; do not add "
        "workouts or exercise on those days. Review the checklist weekly and "
        "restart gently after a missed day."
    )
    return (workout_plan + "\n\n" if workout_plan else "") + habit_section


def safe_response_correction(
    goals: dict,
    intents: list[str],
    profile: dict | None = None,
) -> str:
    """Provide a complete fallback containing every requested feature."""
    sections = []
    has_workout = "workout" in intents
    has_habit = "habit" in intents

    if has_workout:
        sections.append(
            safe_workout_correction(
                goals,
                include_recovery_activities=has_habit,
            )
        )
    if "nutrition" in intents:
        sections.append(_safe_meal_plan(profile or {}))
    if "motivation" in intents:
        sections.append(
            "## Motivational Tip\n"
            "Progress comes from returning to a manageable routine, not from "
            "doing everything every day. Choose one small action for today and "
            "recognize that completing it counts."
        )
    if has_habit:
        sections.append(
            safe_habit_correction(goals, include_workout=not has_workout)
        )
    return "\n\n".join(sections)


def _safe_meal_plan(profile: dict) -> str:
    """Create a simple fallback menu that respects the saved dietary preference."""
    preference = profile.get("dietary_preference", "Vegetarian")
    if preference == "Non-Vegetarian":
        title = "## Simple Meal Plan"
        days = [
            ("Poha with curd", "Chicken with rice and vegetables", "Fruit", "Dal and roti"),
            ("Egg bhurji with roti", "Rajma with rice", "Curd", "Vegetable khichdi"),
            ("Idli with sambar", "Fish with rice and vegetables", "Banana", "Chana with roti"),
            ("Besan chilla", "Chicken and vegetable rice bowl", "Roasted chana", "Dal, roti, and vegetables"),
            ("Dosa with sambar", "Chole with rice", "Seasonal fruit", "Paneer and vegetables"),
            ("Boiled eggs and poha", "Dal with rice and vegetables", "Curd", "Chicken and roti"),
            ("Vegetable upma", "Fish with rice", "Fruit", "Rajma with roti"),
        ]
    elif preference == "Vegan":
        title = "## Vegan Meal Plan"
        days = [
            ("Poha with peas", "Dal, rice, and seasonal vegetables", "Roasted chana", "Roti with chickpea curry"),
            ("Vegetable upma", "Rajma with rice", "Banana", "Lentil and vegetable soup with roti"),
            ("Idli with sambar", "Chana salad with roti", "Seasonal fruit", "Vegetable khichdi"),
            ("Besan chilla", "Dal with rice and vegetables", "Peanuts or roasted chana", "Roti with mixed vegetables"),
            ("Dosa with sambar", "Chole with rice", "Fruit", "Vegetable pulao with lentils"),
            ("Oats with fruit", "Lentil soup with roti", "Roasted makhana", "Chickpea and vegetable bowl"),
            ("Vegetable poha", "Rajma and rice", "Seasonal fruit", "Dal, roti, and vegetables"),
        ]
    else:
        title = "## Vegetarian Meal Plan"
        days = [
            ("Poha with peas and curd", "Dal, rice, and seasonal vegetables", "Banana", "Roti with paneer and vegetables"),
            ("Vegetable upma with curd", "Rajma with rice", "Fruit", "Lentil and vegetable soup with roti"),
            ("Idli with sambar", "Chana salad with roti", "Curd", "Vegetable khichdi"),
            ("Besan chilla with curd", "Dal with rice and vegetables", "Roasted chana", "Roti with paneer bhurji"),
            ("Dosa with sambar", "Chole with rice", "Seasonal fruit", "Vegetable pulao with curd"),
            ("Oats with milk and fruit", "Lentil soup with roti", "Roasted makhana", "Chickpea and vegetable bowl"),
            ("Vegetable poha", "Rajma and rice", "Curd or fruit", "Dal, roti, and vegetables"),
        ]
    lines = [title + " (simple, flexible portions; no calorie targets)"]
    for index, (breakfast, lunch, snack, dinner) in enumerate(days, start=1):
        lines.extend([
            f"### Meal Plan — Day {index}",
            f"- Breakfast: {breakfast}.",
            f"- Lunch: {lunch}.",
            f"- Snack: {snack}.",
            f"- Dinner: {dinner}.",
        ])
    lines.append(
        "Use familiar, affordable ingredients and adjust portions to appetite; "
        "check labels for any allergies or dietary restrictions."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public: Output validation
# ---------------------------------------------------------------------------

def validate_output(text: str) -> str:
    """
    Post-process the model's response before displaying it to the user.

    - Strips leading/trailing whitespace.
    - Falls back to a safe message if the response is empty.
    - Appends the health disclaimer exactly once.

    Args:
        text: The raw response string from the model.

    Returns:
        The cleaned response string with the health disclaimer appended.
    """
    if not text or not text.strip():
        text = (
            "I wasn't able to generate a response. "
            "Please try rephrasing your question."
        )

    cleaned = text.strip()

    # Guard: only append the disclaimer if the full, properly-formatted
    # disclaimer is not already present.  We check for the unique structural
    # anchor "\n\n---\n⚠️" rather than the full stripped text, so that a
    # model response that merely *quotes* part of the disclaimer text does
    # not cause us to skip appending the real formatted disclaimer.
    _DISCLAIMER_ANCHOR = "\n\n---\n⚠️"
    if _DISCLAIMER_ANCHOR in cleaned:
        return cleaned

    return cleaned + HEALTH_DISCLAIMER
