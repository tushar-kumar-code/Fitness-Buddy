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

MAX_INPUT_LENGTH = 500  # characters

HEALTH_DISCLAIMER = (
    "\n\n---\n"
    "⚠️ *This is AI-generated information for general guidance only. "
    "It is not a substitute for professional medical advice, diagnosis, or treatment. "
    "Always consult a qualified healthcare professional before starting any "
    "fitness or nutrition program.*"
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

    # Off-topic check
    for keyword in _OFF_TOPIC_KEYWORDS:
        if keyword in lowered:
            return (
                False,
                "I'm Fitness Buddy — I can only help with fitness, nutrition, "
                "motivation, and healthy habits. Please ask me something in those areas!",
            )

    # Unsafe fitness/diet request check
    for keyword in _UNSAFE_FITNESS_KEYWORDS:
        if keyword in lowered:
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
]

# Day-label patterns used by LLMs when producing weekly plans.
import re as _re

_DAY_NAME_PATTERNS = _re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"day\s*[1-7])\b",
    _re.IGNORECASE,
)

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
    is_workout_intent = (intent == "" or intent == "workout")

    if is_workout_intent:
        # ── Check 1: too many workout days ─────────────────────────────────
        # Only count day-name tokens that appear on lines NOT labelled as rest
        # or recovery, to prevent false warnings in valid N-workout plans.
        max_days = goals.get("workout_days_per_week") if goals else None
        if max_days is not None:
            workout_day_tokens: set[str] = set()
            for line in text.splitlines():
                stripped = line.strip()
                if _REST_DAY_PATTERN.search(stripped):
                    continue
                for m in _DAY_NAME_PATTERNS.finditer(stripped):
                    workout_day_tokens.add(m.group(0).lower())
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
