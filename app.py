"""
app.py
Fitness Buddy — AI-powered conversational fitness assistant.
Powered by IBM Granite (ibm/granite-4-h-small) via watsonx.ai.
"""

import streamlit as st
import watsonx_client
from prompts import detect_intents, get_system_prompt
from guardrails import (
    validate_input,
    validate_output,
    validate_goals,
    validate_response,
    get_critical_response_issues,
    safe_response_correction,
    get_allergen_safety_context,
    get_requested_workout_duration,
    get_requested_workout_days,
)

# ---------------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Fitness Buddy",
    page_icon="🏋️",
    layout="centered",
)

# ---------------------------------------------------------------------------
# Session state: initialise before sidebar renders
# ---------------------------------------------------------------------------

if "fitness_profile" not in st.session_state:
    st.session_state.fitness_profile = {}

if "fitness_goals" not in st.session_state:
    st.session_state.fitness_goals = {}

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🏋️ Fitness Buddy")
    st.caption("AI-powered fitness assistant")
    st.divider()

    st.markdown("**Powered by**")
    st.code("ibm/granite-4-h-small", language=None)
    st.caption(f"IBM watsonx.ai · {watsonx_client.REGION}")

    st.divider()

    st.markdown("**What I can help with:**")
    st.markdown(
        "- 🏃 Home workout plans\n"
        "- 🥗 Nutrition & meal ideas\n"
        "- 💪 Daily motivation\n"
        "- 📅 Healthy habit building\n"
        "- 💬 General fitness questions"
    )

    st.divider()

    # ── My Fitness Profile ──────────────────────────────────────────────
    st.markdown("**👤 My Fitness Profile**")

    _profile = st.session_state.fitness_profile

    _age = st.number_input(
        "Age",
        min_value=1,
        max_value=120,
        value=int(_profile.get("age", 25)),
        step=1,
        help="Your age in years (1–120)",
    )
    _height = st.number_input(
        "Height (cm)",
        min_value=50,
        max_value=300,
        value=int(_profile.get("height_cm", 170)),
        step=1,
        help="Your height in centimetres (50–300)",
    )
    _weight = st.number_input(
        "Current Weight (kg)",
        min_value=10,
        max_value=500,
        value=int(_profile.get("weight_kg", 70)),
        step=1,
        help="Your current weight in kilograms (10–500)",
    )
    _gender = st.selectbox(
        "Gender (optional)",
        options=["Prefer not to say", "Male", "Female", "Non-binary / Other"],
        index=["Prefer not to say", "Male", "Female", "Non-binary / Other"].index(
            _profile.get("gender", "Prefer not to say")
        ),
    )
    _activity = st.selectbox(
        "Activity Level",
        options=["Beginner", "Moderate", "Active"],
        index=["Beginner", "Moderate", "Active"].index(
            _profile.get("activity_level", "Beginner")
        ),
    )
    _diet = st.selectbox(
        "Dietary Preference",
        options=["Non-Vegetarian", "Vegetarian", "Vegan"],
        index=["Non-Vegetarian", "Vegetarian", "Vegan"].index(
            _profile.get("dietary_preference", "Non-Vegetarian")
        ),
    )

    if st.button("💾 Save Profile", use_container_width=True):
        _errors = []
        if not (1 <= _age <= 120):
            _errors.append("Age must be between 1 and 120.")
        if not (50 <= _height <= 300):
            _errors.append("Height must be between 50 and 300 cm.")
        if not (10 <= _weight <= 500):
            _errors.append("Weight must be between 10 and 500 kg.")

        if _errors:
            for _err in _errors:
                st.warning(_err)
        else:
            st.session_state.fitness_profile = {
                "age": _age,
                "height_cm": _height,
                "weight_kg": _weight,
                "gender": _gender,
                "activity_level": _activity,
                "dietary_preference": _diet,
            }
            st.success("Profile saved!")

    if st.session_state.fitness_profile:
        _p = st.session_state.fitness_profile
        st.caption(
            f"Age {_p['age']} · {_p['height_cm']} cm · {_p['weight_kg']} kg · "
            f"{_p['activity_level']} · {_p['dietary_preference']}"
        )

    st.divider()

    # ── My Fitness Goals ────────────────────────────────────────────────
    st.markdown("**🎯 My Fitness Goals**")

    _GOAL_OPTIONS = [
        "Weight Loss",
        "Muscle Building",
        "Improve Stamina",
        "General Fitness",
        "Flexibility",
        "Other",
    ]
    _LOCATION_OPTIONS = ["Home", "Gym", "Both"]
    _TIME_OPTIONS     = [15, 30, 45, 60]
    _DAYS_OPTIONS     = [2, 3, 4, 5, 6]
    _EQUIP_OPTIONS    = ["No equipment", "Basic equipment", "Full gym equipment"]

    _goals = st.session_state.fitness_goals

    # Resolve saved goal back to selectbox value + optional custom text
    _saved_goal = _goals.get("fitness_goal", "Weight Loss")
    if _saved_goal in _GOAL_OPTIONS:
        _goal_select_default = _saved_goal
        _custom_goal_default = ""
    else:
        _goal_select_default = "Other"
        _custom_goal_default = _saved_goal

    _goal_select = st.selectbox(
        "Fitness Goal",
        options=_GOAL_OPTIONS,
        index=_GOAL_OPTIONS.index(_goal_select_default),
    )

    _custom_goal = ""
    if _goal_select == "Other":
        _custom_goal = st.text_input(
            "Describe your goal",
            value=_custom_goal_default,
            max_chars=100,
            placeholder="e.g. Train for a 5K run",
        )

    _location = st.selectbox(
        "Preferred Workout Location",
        options=_LOCATION_OPTIONS,
        index=_LOCATION_OPTIONS.index(_goals.get("workout_location", "Home")),
    )

    _workout_time = st.selectbox(
        "Daily Workout Time (minutes)",
        options=_TIME_OPTIONS,
        index=_TIME_OPTIONS.index(_goals.get("workout_time_min", 30)),
    )

    _target_weight = st.number_input(
        "Target Weight (kg) — optional",
        min_value=0,
        max_value=500,
        value=int(_goals.get("target_weight_kg", 0)),
        step=1,
        help="Leave at 0 to skip. Valid range: 10–500 kg.",
    )

    _workout_days = st.selectbox(
        "Workout Days Per Week",
        options=_DAYS_OPTIONS,
        index=_DAYS_OPTIONS.index(_goals.get("workout_days_per_week", 4)),
    )

    _equipment = st.selectbox(
        "Available Equipment",
        options=_EQUIP_OPTIONS,
        index=_EQUIP_OPTIONS.index(_goals.get("equipment", "No equipment")),
    )

    if st.button("💾 Save Goals", use_container_width=True):
        _goal_errors = []

        # Resolve the actual goal string
        if _goal_select == "Other":
            _resolved_goal = _custom_goal.strip()
            if not _resolved_goal:
                _goal_errors.append("Please describe your custom goal.")
        else:
            _resolved_goal = _goal_select

        # Validate optional target weight
        if _target_weight != 0 and not (10 <= _target_weight <= 500):
            _goal_errors.append("Target weight must be between 10 and 500 kg (or 0 to skip).")

        if _goal_errors:
            for _ge in _goal_errors:
                st.warning(_ge)
        else:
            _goals_dict = {
                "fitness_goal":          _resolved_goal,
                "workout_location":      _location,
                "workout_time_min":      _workout_time,
                "workout_days_per_week": _workout_days,
                "equipment":             _equipment,
            }
            if _target_weight != 0:
                _goals_dict["target_weight_kg"] = _target_weight
            st.session_state.fitness_goals = _goals_dict
            st.success("Goals saved!")
            _goal_warning = validate_goals(_goals_dict)
            if _goal_warning:
                st.warning(_goal_warning)

    if st.session_state.fitness_goals:
        _g = st.session_state.fitness_goals
        _tw_part = (
            f" · Target {_g['target_weight_kg']} kg"
            if "target_weight_kg" in _g else ""
        )
        st.caption(
            f"{_g['fitness_goal']} · {_g['workout_location']} · "
            f"{_g['workout_time_min']} min/day · {_g['workout_days_per_week']}x/week"
            f"{_tw_part} · {_g['equipment']}"
        )

    st.divider()

    st.markdown("**⚠️ Health Disclaimer**")
    st.caption(
        "This app provides AI-generated information for general guidance only. "
        "It is not a substitute for professional medical advice. "
        "Consult a healthcare professional before starting any new fitness "
        "or nutrition program."
    )

    st.divider()

    st.markdown("**🤖 AI Ethics**")
    st.caption(
        "Responses are generated by IBM Granite and may contain inaccuracies "
        "or reflect biases in training data. Use as a starting point, "
        "not as authoritative advice."
    )

# ---------------------------------------------------------------------------
# Model availability check (once per session)
# ---------------------------------------------------------------------------

if "model_ok" not in st.session_state:
    st.session_state.model_ok = False
    st.session_state.model_error = ""
    try:
        watsonx_client.check_model()
        st.session_state.model_ok = True
    except Exception as exc:
        st.session_state.model_error = str(exc)

# ---------------------------------------------------------------------------
# Main header
# ---------------------------------------------------------------------------

st.title("🏋️ Fitness Buddy")
st.caption("Your AI-powered fitness assistant — powered by IBM Granite")

if not st.session_state.model_ok:
    st.error(
        f"⚠️ Could not connect to IBM Granite ({watsonx_client.MODEL_ID}). "
        f"{st.session_state.model_error}\n\n"
        "Verify WATSONX_API_KEY, WATSONX_PROJECT_ID, WATSONX_REGION, "
        "WATSONX_API_URL, and the watsonx.ai service association."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Session state: chat history
# ---------------------------------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

# ---------------------------------------------------------------------------
# Welcome message (shown only when history is empty)
# ---------------------------------------------------------------------------

if not st.session_state.messages:
    st.markdown(
        "> 👋 **Welcome!** I'm Fitness Buddy. Ask me about home workouts, "
        "nutrition, motivation, or healthy habits. Use the quick-start buttons "
        "below or just type your question!"
    )

# ---------------------------------------------------------------------------
# Quick-start suggestion buttons
# ---------------------------------------------------------------------------

if not st.session_state.messages:
    st.markdown("**Quick starts:**")
    col1, col2, col3, col4 = st.columns(4)
    suggestions = {
        col1: ("🏃 Workout", "Give me a beginner home workout routine."),
        col2: ("🥗 Nutrition", "What are some simple healthy meal ideas?"),
        col3: ("💪 Daily inspiration", "Give me today's fitness inspiration and one practical action."),
        col4: ("📅 Habits", "How do I build and track a healthy daily routine?"),
    }
    for col, (label, prompt_text) in suggestions.items():
        with col:
            if st.button(label, use_container_width=True):
                st.session_state.pending_input = prompt_text
                st.rerun()

# ---------------------------------------------------------------------------
# Render chat history
# ---------------------------------------------------------------------------

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ---------------------------------------------------------------------------
# Handle a pending input (from quick-start buttons)
# ---------------------------------------------------------------------------

pending = st.session_state.get("pending_input", None)
if pending:
    del st.session_state["pending_input"]

# ---------------------------------------------------------------------------
# Chat input
# ---------------------------------------------------------------------------

user_input = st.chat_input("Ask me about fitness, nutrition, or healthy habits…")

# Prefer the quick-start pending input over direct chat input
active_input = pending or user_input

if active_input:
    # ── 1. Validate input ────────────────────────────────────────────────
    is_valid, error_msg = validate_input(active_input)
    if not is_valid:
        st.warning(error_msg)
        st.stop()

    # ── 2. Display user message ──────────────────────────────────────────
    st.session_state.messages.append({"role": "user", "content": active_input})
    with st.chat_message("user"):
        st.markdown(active_input)

    # ── 3. Detect intent and select system prompt ────────────────────────
    intents = detect_intents(active_input)
    generation_goals = dict(st.session_state.fitness_goals)
    if "habit" in intents:
        generation_goals["workout_days_per_week"] = 4

    profile_for_generation = dict(st.session_state.fitness_profile)
    lowered_input = active_input.lower()
    if "non-vegetarian" in lowered_input or "non vegetarian" in lowered_input:
        profile_for_generation["dietary_preference"] = "Non-Vegetarian"
    elif "vegan" in lowered_input:
        profile_for_generation["dietary_preference"] = "Vegan"
    elif "vegetarian" in lowered_input and "non-vegetarian" not in lowered_input:
        profile_for_generation["dietary_preference"] = "Vegetarian"
    system_prompt = get_system_prompt(
        intents,
        profile=profile_for_generation,
        goals=generation_goals,
    )
    system_prompt += get_allergen_safety_context(active_input)
    requested_duration = None
    if "workout" in intents or "habit" in intents:
        requested_days = get_requested_workout_days(active_input)
        if requested_days:
            generation_goals["workout_days_per_week"] = requested_days
            system_prompt += (
                "\n\nCurrent request: the weekly plan must contain exactly "
                "4 workout days and exactly 3 Rest Days. This explicit request "
                "overrides a different saved workout frequency."
            )
    if "workout" in intents:
        requested_duration = get_requested_workout_duration(active_input)
        if requested_duration:
            generation_goals["workout_time_min"] = requested_duration
            system_prompt += (
                f"\n\nCurrent request: each workout session must last exactly "
                f"{requested_duration} minutes. This request overrides any "
                "different saved duration."
            )

    # ── 4. Build message list for the API ───────────────────────────────
    # System prompt + full conversation history
    api_messages = [{"role": "system", "content": system_prompt}]
    api_messages += [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages
        if m["role"] in ("user", "assistant")
    ]

    # ── 5. Call IBM Granite ──────────────────────────────────────────────
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                raw_reply = watsonx_client.chat(api_messages)
                reply = validate_output(raw_reply)
                critical = get_critical_response_issues(
                    raw_reply,
                    generation_goals,
                    intents,
                    profile=profile_for_generation,
                )
                if critical:
                    correction_prompt = (
                        "The previous response was rejected for these constraints: "
                        + " ".join(critical)
                        + " Return a corrected answer that follows every saved "
                        "workout, nutrition, rest-day, and safety constraint."
                    )
                    retry_messages = api_messages + [
                        {"role": "user", "content": correction_prompt}
                    ]
                    raw_retry = watsonx_client.chat(retry_messages)
                    reply = validate_output(raw_retry)
                    retry_critical = get_critical_response_issues(
                        raw_retry,
                        generation_goals,
                        intents,
                        profile=profile_for_generation,
                    )
                    if retry_critical:
                        reply = validate_output(
                            safe_response_correction(
                                generation_goals,
                                intents,
                                profile=profile_for_generation,
                            )
                        )
            except EnvironmentError as exc:
                reply = None
                st.error(f"Configuration error: {exc}")
            except RuntimeError as exc:
                reply = None
                st.error(f"The assistant encountered an error. Please try again.\n\n*{exc}*")
            except Exception as exc:
                reply = None
                st.error("An unexpected error occurred. Please try again.")

        if reply:
            # Deterministic post-generation scan — show advisory warnings
            # above the response without altering or discarding it.
            for _warn in validate_response(
                reply, generation_goals, intents
            ):
                st.warning(_warn)
            st.markdown(reply)
            st.session_state.messages.append({"role": "assistant", "content": reply})

# ---------------------------------------------------------------------------
# Clear chat button (bottom of sidebar)
# ---------------------------------------------------------------------------

with st.sidebar:
    st.divider()
    if st.button("🗑️ Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
