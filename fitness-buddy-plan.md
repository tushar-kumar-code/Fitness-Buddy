# Fitness Buddy — Implementation Plan

## Overview

Build a simple AI-powered conversational fitness assistant for the IBM Edunet Foundation internship (Problem Statement #13).
The app is a single-page Streamlit chat interface that calls **IBM Granite** (`ibm/granite-4-h-small`) via the **watsonx.ai Chat API**.
The user types a fitness-related query; the app classifies the intent, injects the appropriate system prompt, calls the model, and returns the response.

**Scope:** No database, no authentication layer, no extra frameworks. Minimal dependencies. Real IBM Granite API only.

---

## Verified IBM Configuration

| Item | Value |
|---|---|
| Model ID | `ibm/granite-4-h-small` |
| Model status | Active — available in Dallas (us-south), multitenant |
| Max output tokens | `1000` |
| Chat API endpoint | `POST https://us-south.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-10-09` |
| IAM token URL | `POST https://iam.cloud.ibm.com/identity/token` |
| IAM grant type | `urn:ibm:params:oauth:grant-type:apikey` |
| IAM token field | `access_token` |
| Text Generation API | Deprecated (Feb 2026) — **not used** |

---

## Folder Structure

```
Fitness Buddy/
├── app.py               # Streamlit entry point — chat UI and session state
├── watsonx_client.py    # IAM auth + Chat API wrapper
├── prompts.py           # System prompts mapped to fitness intents
├── guardrails.py        # Input/output validation and disclaimer injection
├── .env                 # API_KEY, PROJECT_ID — never committed
├── .env.example         # Safe credential template for sharing
├── requirements.txt     # Pinned dependencies
└── README.md            # Setup, run instructions, health disclaimer
```

---

## Dependencies

```
streamlit
requests
python-dotenv
```

No LangChain, no IBM SDK, no additional frameworks.

---

## IBM Integration Approach

### 1. IAM Authentication (`watsonx_client.py`)
- On first call, POST to `https://iam.cloud.ibm.com/identity/token` with `Content-Type: application/x-www-form-urlencoded` and body `grant_type=urn:ibm:params:oauth:grant-type:apikey&apikey=<API_KEY>`.
- Read `access_token` from the response.
- Cache the token for the session; re-fetch if expired (tokens last ~1 hour).

### 2. Chat API Call (`watsonx_client.py`)
- POST to `https://us-south.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-10-09`.
- Headers: `Authorization: Bearer <access_token>`, `Content-Type: application/json`.
- Body: `{ "model_id": "ibm/granite-4-h-small", "project_id": "<PROJECT_ID>", "messages": [...], "max_tokens": 1000 }`.
- Extract reply from `response["choices"][0]["message"]["content"]`.

### 3. Model Availability Check
- On app startup, perform a minimal chat call (single short message).
- If the model returns an error, display a clear error message in the UI.
- Never silently replace `ibm/granite-4-h-small` with another model.

### 4. Credentials
- Loaded from `.env` via `python-dotenv`.
- `.env` is never committed (added to `.gitignore`).
- `.env.example` documents required variable names without values.

---

## Sub-Tasks

### Sub-Task 1 — Project Scaffold
**Status:** `[x] done`

**Intent:** Establish the project skeleton so all subsequent sub-tasks have a consistent base to build on.

**Expected Outcomes:**
- `requirements.txt` exists with the three pinned dependencies.
- `.env.example` documents `WATSONX_API_KEY` and `WATSONX_PROJECT_ID`.
- `README.md` contains setup steps, run command, and health disclaimer.
- `.gitignore` excludes `.env` and common Python artifacts.

**Todo List:**
1. Create `requirements.txt` with `streamlit`, `requests`, `python-dotenv`.
2. Create `.env.example` with placeholder values for `WATSONX_API_KEY` and `WATSONX_PROJECT_ID`.
3. Create `.gitignore` covering `.env`, `__pycache__/`, `*.pyc`, `.streamlit/secrets.toml`.
4. Create `README.md` skeleton with: project description, prerequisites, setup instructions (`pip install -r requirements.txt`, create `.env`), run command (`streamlit run app.py`), and health disclaimer.

**Relevant Context:** No existing files. All files created from scratch.

---

### Sub-Task 2 — IBM watsonx Client
**Status:** `[x] done`

**Intent:** Encapsulate all IBM API communication in one module so the rest of the app never handles raw HTTP or credentials.

**Expected Outcomes:**
- `watsonx_client.py` exposes two public functions: `check_model()` and `chat(messages)`.
- `check_model()` returns `True` if `ibm/granite-4-h-small` is reachable, raises a descriptive error otherwise.
- `chat(messages)` accepts a list of `{"role": ..., "content": ...}` dicts and returns the model's reply string.
- IAM token is fetched once and cached; re-fetched automatically on expiry.
- Credentials are read from environment variables only — never hardcoded.

**Todo List:**
1. Create `watsonx_client.py`.
2. Implement `_get_iam_token()` — POST to IAM URL, return `access_token`, cache with expiry timestamp.
3. Implement `_get_headers()` — calls `_get_iam_token()`, returns auth + content-type headers.
4. Implement `chat(messages)` — POST to Chat API endpoint, extract and return reply content, raise on HTTP errors.
5. Implement `check_model()` — sends a minimal probe message, returns `True` or raises `RuntimeError` with the model ID in the message.

**Relevant Context:**
- IAM URL: `https://iam.cloud.ibm.com/identity/token`
- Chat endpoint: `https://us-south.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-10-09`
- Model ID: `ibm/granite-4-h-small`
- Max tokens: `1000`
- Env vars: `WATSONX_API_KEY`, `WATSONX_PROJECT_ID`

---

### Sub-Task 3 — Prompts and Guardrails
**Status:** `[x] done`

**Intent:** Keep the model focused on fitness topics and ensure every response is safe, relevant, and accompanied by a health disclaimer.

**Expected Outcomes:**
- `prompts.py` maps four intent categories (`workout`, `nutrition`, `motivation`, `habit`) to system prompts, plus a default fallback.
- `guardrails.py` exposes `validate_input(text)` and `validate_output(text)`.
- `validate_input` rejects empty input, input exceeding 500 characters, and clearly off-topic requests (e.g. coding, legal, financial queries).
- `validate_output` appends a standard health disclaimer to every response.

**Todo List:**
1. Create `prompts.py` with a `get_system_prompt(intent)` function and an `detect_intent(text)` function using keyword matching.
2. Create `guardrails.py` with `validate_input(text)` — returns `(is_valid: bool, error_message: str)`.
3. Add off-topic keyword blocklist to `validate_input` (e.g. "code", "legal", "finance", "stock", "politics").
4. Implement `validate_output(text)` — appends a one-line health disclaimer.
5. Define the disclaimer constant: `"⚠️ This is AI-generated advice. Always consult a qualified healthcare professional before starting any fitness or nutrition program."`

**Relevant Context:**
- Intent categories align with the five required features: workout recommendations, meal suggestions, motivational tips, habit guidance, and general fitness chat.
- Keyword matching is sufficient — no ML classifier needed.

---

### Sub-Task 4 — Streamlit UI
**Status:** `[x] done`

**Intent:** Deliver the complete user-facing chat interface that ties all modules together.

**Expected Outcomes:**
- `app.py` renders a clean chat interface with message history.
- Sidebar shows app title, model info (`ibm/granite-4-h-small`), and health disclaimer.
- On load, `check_model()` is called; a clear error banner is shown if the model is unavailable.
- User input is validated by `guardrails.validate_input` before any API call.
- System prompt is selected via `prompts.detect_intent` and prepended to the message list.
- Model response is passed through `guardrails.validate_output` before display.
- Session state preserves chat history within the browser session.
- Spinner shown while waiting for model response.

**Todo List:**
1. Create `app.py` with `st.set_page_config` (title, icon).
2. Add sidebar with app name, model badge, and disclaimer text.
3. Initialise `st.session_state.messages` list on first load.
4. Call `check_model()` once on startup using `st.cache_resource` or a session flag; show `st.error` on failure.
5. Render chat history with `st.chat_message`.
6. Add `st.chat_input` for user message entry.
7. On submission: run `validate_input` → detect intent → build message list with system prompt → call `watsonx_client.chat()` → run `validate_output` → append and display response.
8. Show `st.spinner` during the API call.
9. Handle exceptions from `watsonx_client` with `st.error` — no raw tracebacks shown to the user.

**Relevant Context:**
- Imports: `watsonx_client`, `prompts`, `guardrails`.
- Session state key: `messages` (list of `{"role", "content"}` dicts).
- Do not store API keys in session state or render them anywhere in the UI.

---

### Sub-Task 5 — Polish and Final Review
**Status:** `[x] done`

**Intent:** Ensure the app is presentable, safe, and complete before submission.

**Expected Outcomes:**
- `README.md` is complete with all setup steps, environment variable instructions, and the health disclaimer.
- UI has a consistent, clean appearance with no placeholder text or debug output.
- No credentials, tokens, or internal errors are ever surfaced in the UI.
- All five required features are reachable through the chat interface.
- AI ethics note is visible in the sidebar (bias acknowledgement, AI-generated content warning).

**Todo List:**
1. Complete `README.md` — add IBM Cloud Lite account setup, watsonx project creation steps, and feature overview.
2. Add AI ethics and governance note to sidebar in `app.py`.
3. Verify the off-topic blocklist in `guardrails.py` does not accidentally block valid fitness queries.
4. Confirm `max_tokens=1000` is set correctly in `watsonx_client.py`.
5. Final check: no hardcoded credentials, no print/debug statements left in code, no fake AI responses.

---

## AI Ethics and Governance

- The app surfaces a health disclaimer on every AI response.
- The sidebar acknowledges that responses are AI-generated and may reflect biases present in the training data.
- Input guardrails prevent misuse for non-fitness topics.
- No user data is stored or logged.

---

## Health Disclaimer

> ⚠️ This app provides AI-generated fitness and nutrition information for educational purposes only.
> It is not a substitute for professional medical advice, diagnosis, or treatment.
> Always consult a qualified healthcare professional before starting any fitness or nutrition program.
