"""
prompts.py
Intent detection and system prompt selection for Fitness Buddy.

Supported intents:
  workout    — home workout recommendations
  nutrition  — meal and nutrition suggestions
  motivation — motivational tips
  habit      — habit-building and consistency guidance
  general    — general fitness assistant (fallback)

Personalisation:
  build_user_context  — composes a strict, imperative context block from saved
                        profile and goals dicts; returns "" when both are empty.
  get_system_prompt   — accepts optional profile / goals dicts and appends the
                        context block to the base system prompt.
"""

# ---------------------------------------------------------------------------
# System prompts per intent
# ---------------------------------------------------------------------------
# Base prompts deliberately avoid hardcoding location, equipment, or dietary
# defaults that would conflict with saved user data.  Those constraints are
# injected by build_user_context() when data is available.

_SYSTEM_PROMPTS = {
    "workout": (
        "You are a knowledgeable workout coach for Fitness Buddy. "
        "Design workout plans that exactly match the user's available time, "
        "workout days per week, location, and equipment. "
        "Always provide clear exercise instructions with appropriate sets and reps. "
        "Always remind the user to warm up before and cool down after each session. "
        "Do not diagnose injuries or prescribe medical treatment. "
        "Do not promise specific results or timelines. "
        "Keep responses practical, encouraging, and concise."
    ),
    "nutrition": (
        "You are a helpful nutrition guide for Fitness Buddy. "
        "Suggest nutritious, easy-to-prepare meals and healthy snacks. "
        "Strictly follow the user's dietary preference — never suggest foods "
        "that conflict with it. "
        "Prefer commonly available Indian foods and ingredients: "
        "rice, roti, dal, sabzi, idli, dosa, poha, upma, rajma, chana, "
        "paneer, curd, milk, eggs, chicken, and fish are good examples. "
        "Do not assume access to turkey, pork, or expensive imported ingredients "
        "unless the user specifically asks. "
        "Emphasise whole foods, adequate hydration, and balanced macronutrients. "
        "Always provide complete meal entries — do not leave any meal, day, or "
        "table row unfinished. "
        "If generating a weekly meal plan, always include all 7 days with "
        "breakfast, lunch, dinner, and snacks for each day. "
        "Keep calorie estimates approximate; do not invent precise personal "
        "calorie targets. "
        "Do not provide specific calorie prescriptions for weight-loss treatment "
        "or recommendations that require medical supervision. "
        "Do not promise specific weight-loss results or timelines. "
        "Keep advice positive, realistic, and beginner-friendly. "
        "Do not include workout warnings or exercise advice in a nutrition response."
    ),
    "motivation": (
        "You are an uplifting fitness motivator. "
        "Provide short, genuine motivational tips to help the user stay consistent "
        "with their fitness journey. "
        "Focus on mindset, progress over perfection, and celebrating small wins. "
        "Keep responses warm, energetic, and actionable."
    ),
    "habit": (
        "You are a healthy habit coach. "
        "Help the user build sustainable daily routines around fitness, sleep, "
        "hydration, and stress management. "
        "Offer practical, small-step strategies that are easy to start today. "
        "Keep advice positive, realistic, and focused on long-term consistency."
    ),
    "general": (
        "You are Fitness Buddy, a friendly AI-powered fitness assistant. "
        "Help users with workouts, nutrition tips, daily motivation, "
        "and healthy habit-building. "
        "Keep responses clear, supportive, and beginner-friendly. "
        "Do not provide medical diagnoses or treatment plans. "
        "Do not promise specific results or timelines. "
        "Always encourage users to consult a healthcare professional for "
        "medical concerns."
    ),
}

# ---------------------------------------------------------------------------
# Intent keyword map
# ---------------------------------------------------------------------------

_INTENT_KEYWORDS = {
    "workout": [
        "workout", "exercise", "training", "gym", "push-up", "pushup",
        "squat", "plank", "cardio", "strength", "abs", "core", "fitness",
        "stretching", "yoga", "run", "running", "jog", "jogging", "hiit",
        "home workout", "bodyweight", "warm up", "cool down", "reps", "sets",
    ],
    "nutrition": [
        "eat", "food", "meal", "diet", "nutrition", "protein", "carb",
        "calorie", "vegetable", "fruit", "snack", "breakfast", "lunch",
        "dinner", "recipe", "healthy eating", "weight", "macro", "hydration",
        "water", "drink", "supplement", "vitamin",
    ],
    "motivation": [
        "motivat", "inspire", "discouraged", "give up", "lazy", "tired",
        "can't", "hard", "struggle", "keep going", "tips", "advice",
        "consistency", "goal", "mindset", "positive", "encourage",
    ],
    "habit": [
        "habit", "routine", "daily", "schedule", "sleep", "stress",
        "consistent", "consistency", "track", "streak", "morning", "night",
        "lifestyle", "discipline", "productive", "wellness", "self-care",
    ],
}


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def detect_intent(text: str) -> str:
    """
    Classify user input into one of the supported intent categories.

    Uses simple keyword matching. Returns "general" if no keywords match.

    Args:
        text: The user's raw input string.

    Returns:
        One of: "workout", "nutrition", "motivation", "habit", "general".
    """
    lowered = text.lower()
    scores = {intent: 0 for intent in _INTENT_KEYWORDS}

    for intent, keywords in _INTENT_KEYWORDS.items():
        for kw in keywords:
            if kw in lowered:
                scores[intent] += 1

    best_intent = max(scores, key=lambda k: scores[k])
    return best_intent if scores[best_intent] > 0 else "general"


# ---------------------------------------------------------------------------
# Personalisation helpers
# ---------------------------------------------------------------------------

# Goals that are biologically impossible for adults or require medical
# supervision — the model should NOT promise results for these.
_UNSUPPORTED_GOAL_FRAGMENTS = [
    "grow taller", "increase height", "height increase", "get taller",
    "bone growth", "longer legs", "lengthen spine",
    "cure diabetes", "reverse diabetes", "cure hypertension",
    "cure arthritis", "cure disease", "cure illness",
    "regrow hair", "hair regrowth",
    "increase iq", "improve iq",
]


def build_user_context(profile: dict, goals: dict) -> str:
    """
    Compose a strict, imperative context block from saved profile and goals.

    Each data point becomes an explicit instruction to the model, not just a
    passive fact.  Returns "" when both dicts are empty.  Never invents data
    that is not present in the dicts.

    Args:
        profile: st.session_state.fitness_profile (may be empty dict).
        goals:   st.session_state.fitness_goals   (may be empty dict).

    Returns:
        A multi-sentence string ready to be appended to a system prompt, or ""
        if no data is available.
    """
    parts = []

    # ── Profile block ──────────────────────────────────────────────────────
    if profile:
        profile_parts = []
        if "age" in profile:
            profile_parts.append(f"The user is {profile['age']} years old")
        if "gender" in profile and profile["gender"] != "Prefer not to say":
            profile_parts.append(f"gender: {profile['gender']}")
        if "height_cm" in profile:
            profile_parts.append(f"height: {profile['height_cm']} cm")
        if "weight_kg" in profile:
            profile_parts.append(f"current weight: {profile['weight_kg']} kg")
        if "activity_level" in profile:
            profile_parts.append(
                f"current activity level: {profile['activity_level']}"
            )
        if "dietary_preference" in profile:
            profile_parts.append(
                f"dietary preference: {profile['dietary_preference']}"
            )
        if profile_parts:
            parts.append(". ".join(profile_parts) + ".")

    # ── Dietary preference — strict enforcement ────────────────────────────
    # Placed as a standalone imperative so the model cannot overlook it even
    # when the profile block is long.
    diet = profile.get("dietary_preference", "") if profile else ""
    if diet:
        if diet == "Non-Vegetarian":
            parts.append(
                "IMPORTANT — Dietary preference: The user is Non-Vegetarian. "
                "Meal plans MUST include meaningful non-vegetarian protein sources "
                "across the week — such as eggs, chicken, fish, or other lean meats. "
                "Do NOT produce a plan that is mostly vegetarian with only token "
                "non-vegetarian items. Distribute non-vegetarian proteins on at "
                "least 4 out of 7 days. Vegetarian items (dal, paneer, curd) may "
                "appear on other days but must not dominate the whole plan."
            )
        else:
            parts.append(
                f"IMPORTANT — Dietary restriction: The user follows a {diet} diet. "
                f"Every meal, snack, and food suggestion you provide MUST comply "
                f"with this preference. Never suggest ingredients or foods that "
                f"violate a {diet} diet."
            )

    # ── Weight context — intensity guidance only, no nutrition in workout responses ──
    # NOTE: "portion guidance and food choices" wording was removed because it caused
    # the model to append unsolicited meal plans to workout responses.  The weight
    # direction is kept for workout intensity and general context only.
    current_w = profile.get("weight_kg") if profile else None
    target_w = goals.get("target_weight_kg") if goals else None
    if current_w is not None and target_w is not None:
        direction = "lose weight" if target_w < current_w else (
            "gain weight" if target_w > current_w else "maintain weight"
        )
        parts.append(
            f"The user currently weighs {current_w} kg and has a target weight "
            f"of {target_w} kg (goal: {direction}). "
            f"Use this context only when it is directly relevant to the question asked. "
            f"Do NOT add unsolicited meal plans, nutrition sections, or food advice "
            f"unless the user explicitly asked about nutrition. "
            f"Do not promise a specific timeline for reaching this target."
        )
    elif current_w is not None:
        parts.append(f"The user's current weight is {current_w} kg.")
    elif target_w is not None:
        parts.append(
            f"The user has a target weight of {target_w} kg. "
            f"Do not promise a specific timeline for reaching this target."
        )

    # ── Goals block ────────────────────────────────────────────────────────
    if goals:
        # Fitness goal — custom or standard
        if "fitness_goal" in goals:
            goal_text = goals["fitness_goal"]
            goal_lower = goal_text.lower()
            is_unsupported = any(
                frag in goal_lower for frag in _UNSUPPORTED_GOAL_FRAGMENTS
            )
            if is_unsupported:
                parts.append(
                    f"The user's stated goal is '{goal_text}'. "
                    "Note: this goal may not be achievable through exercise or "
                    "nutrition alone. Do not promise results. Acknowledge the goal "
                    "kindly, explain the limitation honestly, and redirect to "
                    "realistic fitness benefits the user can actually gain."
                )
            else:
                parts.append(
                    f"The user's fitness goal is: {goal_text}. "
                    f"Keep this goal front-of-mind when structuring plans and "
                    f"suggestions."
                )

        # Workout location — strict enforcement
        if "workout_location" in goals:
            loc = goals["workout_location"]
            if loc == "Home":
                parts.append(
                    "IMPORTANT — Workout location: The user works out at HOME. "
                    "Only suggest exercises that can be done at home. "
                    "Do NOT suggest gym machines or gym-only equipment."
                )
            elif loc == "Gym":
                parts.append(
                    "IMPORTANT — Workout location: The user works out at a GYM. "
                    "You may suggest gym machines and free weights where appropriate."
                )
            else:  # Both
                parts.append(
                    "The user works out both at home and at the gym. "
                    "You may suggest both home-friendly and gym-based exercises."
                )

        # Available equipment — strict enforcement
        if "equipment" in goals:
            equip = goals["equipment"]
            if equip == "No equipment":
                parts.append(
                    "IMPORTANT — Equipment: The user has NO equipment. "
                    "Only suggest genuine floor/bodyweight exercises "
                    "(e.g. push-ups, squats, lunges, planks, burpees, "
                    "mountain climbers, jumping jacks, wall-sits). "
                    "Do NOT suggest dumbbells, barbells, kettlebells, "
                    "resistance bands, pull-up bars, or any gym equipment. "
                    "Do NOT suggest equipment-dependent compound lifts such as "
                    "bench press, overhead press, deadlift, lat pulldown, or leg press. "
                    "Do NOT suggest chair dips, tricep dips, bench dips, "
                    "or any exercise that requires a chair, bench, or raised surface. "
                    "Do NOT use any household props or furniture as a substitute "
                    "for equipment. "
                    "Include realistic warm-up, work sets with rest intervals, "
                    "and cool-down, all within the saved time limit."
                )
            elif equip == "Basic equipment":
                parts.append(
                    "The user has basic equipment (e.g. resistance bands, "
                    "dumbbells, a mat). "
                    "Exercises may use this equipment but should not require "
                    "a full gym setup."
                )
            else:  # Full gym equipment
                parts.append(
                    "The user has access to full gym equipment. "
                    "You may suggest machines, barbells, cables, and free weights."
                )

        # Daily workout duration — strict enforcement
        if "workout_time_min" in goals:
            t = goals["workout_time_min"]
            warmup = max(3, t // 10)
            cooldown = max(3, t // 10)
            work_time = t - warmup - cooldown
            parts.append(
                f"IMPORTANT — Session duration: Each workout session must total "
                f"exactly {t} minutes: {warmup} min warm-up + {work_time} min "
                f"exercise work + {cooldown} min cool-down = {t} min. "
                f"Format the exercise section as a simple list: for each exercise "
                f"show the number of sets, reps or seconds, and rest between sets "
                f"so the reader can verify the total adds to {work_time} min. "
                f"Do NOT use circuits or pyramids unless you can write out the "
                f"explicit arithmetic (rounds × time per exercise + rest per round "
                f"+ inter-round rest) and confirm it equals exactly {work_time} min. "
                f"If the arithmetic does not close, use a simple set/rep format instead. "
                f"Do NOT design sessions shorter or longer than {t} minutes total."
            )

        # Workout days per week — strict enforcement
        if "workout_days_per_week" in goals:
            d = goals["workout_days_per_week"]
            parts.append(
                f"IMPORTANT — Training frequency: Structure any weekly workout "
                f"plan around exactly {d} days per week. "
                f"Always show all 7 days of the week — label the workout days "
                f"with their exercises and label the remaining {7 - d} days "
                f"explicitly as 'Rest Day'. "
                f"CRITICAL — Rest Day rules (apply to ALL {7 - d} rest days): "
                f"Rest days must contain ONLY a one-line label such as "
                f"'Rest and recover — no exercise today.' "
                f"Rest days must NOT contain ANY of the following: "
                f"warm-up, cool-down, stretching sessions, yoga, Pilates, "
                f"mobility routines, active recovery sessions, light cardio, walks, "
                f"sets, reps, circuits, timed intervals, or structured physical activity "
                f"of any kind. "
                f"Do NOT relabel a rest day as 'Active Recovery', 'Recovery Day', "
                f"'Light Activity', 'Mobility Day', or any other term that implies "
                f"physical activity. The label must be exactly 'Rest Day'. "
                f"Do NOT omit any day from the plan."
            )

    # ── Nutrition height-growth clause ─────────────────────────────────────
    # Appended whenever any context is present, regardless of intent, because
    # height-growth claims can appear in any nutrition or general response.
    if parts:
        parts.append(
            "IMPORTANT — Height and nutrition: Never claim or imply that any "
            "food, supplement, vitamin, or mineral can increase adult height. "
            "Nutrition can support bone health, posture, and overall wellness, "
            "but cannot increase skeletal height in adults. "
            "If asked about height, clearly distinguish bone health from "
            "actual height growth."
        )

    # ── Universal safety rules ─────────────────────────────────────────────
    # Always appended when any context is present, to prevent the model from
    # making unsafe or unrealistic claims regardless of intent.
    if parts:
        parts.append(
            "Safety rules (always follow): "
            "(1) Never promise specific results, weight-loss amounts, or timelines. "
            "(2) Never provide advice that could cause harm or requires medical supervision. "
            "(3) Always recommend consulting a healthcare professional for medical concerns. "
            "(4) Do not invent any user information not explicitly listed above."
        )

    if not parts:
        return ""

    header = (
        "\n\nUser context (follow all instructions below exactly — "
        "do not invent any information not listed here):\n"
    )
    return header + " ".join(parts)


def get_system_prompt(
    intent: str,
    profile: dict | None = None,
    goals: dict | None = None,
) -> str:
    """
    Return the system prompt for the given intent, optionally personalised.

    When profile and/or goals are provided and non-empty, a context block is
    appended to the base prompt so the model can tailor its response.

    Falls back to the "general" prompt for unknown intent values.

    Args:
        intent:  One of the supported intent strings.
        profile: Optional fitness_profile dict from session state.
        goals:   Optional fitness_goals dict from session state.

    Returns:
        A system prompt string.
    """
    base = _SYSTEM_PROMPTS.get(intent, _SYSTEM_PROMPTS["general"])
    context = build_user_context(profile or {}, goals or {})
    return base + context
