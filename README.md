# Fitness Buddy 🏋️

An AI-powered conversational fitness assistant built with IBM Granite and Streamlit.

Developed as part of the **IBM Edunet Foundation Internship — Problem Statement #13**.

## Live Demo

[Open Fitness Buddy](https://tushar-kumar-code-fitness-buddy-app-rsp8gf.streamlit.app/)

---

## Features

- 🏃 **Personalized home workout recommendations**
- 🥗 **Simple nutritious meal suggestions**
- 💪 **Daily motivational tips**
- 📅 **Healthy habit-building and consistency guidance**
- 💬 **Basic conversational fitness assistant**

---

## Technology

| Component | Detail |
|---|---|
| AI Model | IBM Granite (`ibm/granite-4-h-small`) |
| Model provider | IBM watsonx.ai — us-south (Dallas) |
| Chat API | `POST /ml/v1/text/chat?version=2024-10-09` |
| Auth | IBM Cloud IAM (API key → Bearer token) |
| Framework | Streamlit |
| Language | Python 3.9+ |
| IBM Service | IBM Cloud Lite — watsonx.ai |
| Dependencies | `streamlit`, `requests`, `python-dotenv` |

---

## Prerequisites

1. **Python 3.9 or higher** — [Download](https://www.python.org/downloads/)
2. **An IBM Cloud account** (Lite tier is sufficient) — [Sign up free](https://cloud.ibm.com/registration)
3. **A watsonx.ai project** with access to `ibm/granite-4-h-small`

---

## Setup

### Step 1 — Create an IBM Cloud API key

1. Log in to [IBM Cloud](https://cloud.ibm.com).
2. Go to **Manage → Access (IAM) → API keys**.
3. Click **Create +**, give the key a name (e.g. `fitness-buddy-key`), and click **Create**.
4. **Copy the key immediately** — it is only shown once. Store it securely.

### Step 2 — Create a watsonx.ai project and get the Project ID

1. Open [watsonx.ai](https://dataplatform.cloud.ibm.com/wx/home).
2. Click **New project → Create an empty project**.
3. Give the project a name and click **Create**.
4. In the project, go to the **Manage** tab.
5. Copy the **Project ID** shown under the project name.

> **Note:** Ensure your project has the watsonx.ai Runtime service associated.
> From the **Manage** tab, click **Services & integrations → Associate service**
> and add your Watson Machine Learning instance.

### Step 3 — Clone or download this project

```bash
# If using git:
git clone <your-repo-url>
cd "Fitness Buddy"

# Or simply navigate to the project folder.
```

### Step 4 — Install dependencies

```bash
pip install -r requirements.txt
```

### Step 5 — Configure environment variables

**Windows:**
```cmd
if not exist .env copy .env.example .env
```

**macOS / Linux:**
```bash
if [ ! -f .env ]; then cp .env.example .env; fi
```

Open `.env` in any text editor and fill in your credentials:

```
WATSONX_API_KEY=your_ibm_cloud_api_key_here
WATSONX_PROJECT_ID=your_watsonx_project_id_here
WATSONX_REGION=us-south
WATSONX_API_URL=https://us-south.ml.cloud.ibm.com
WATSONX_MODEL_ID=ibm/granite-4-h-small
```

> ⚠️ **Never commit `.env` to version control.** It is already listed in `.gitignore`.
> Keep an existing `.env` rather than copying over it; `.env.example` contains
> placeholders only. The app loads `.env` from the project directory regardless
> of the directory from which Streamlit is launched.

For **Streamlit Community Cloud**, add the same settings to your app's
**Settings → Secrets** using root-level TOML keys such as
`WATSONX_API_KEY` and `WATSONX_PROJECT_ID`. Streamlit exposes root-level secrets
as environment variables, which this app reads. Never commit your actual
secrets.

### Step 6 — Run the app

```bash
streamlit run app.py
```

The app opens automatically in your browser at `http://localhost:8501`.

---

## Usage

1. The homepage loads without requiring IBM credentials. IBM Granite is contacted
   only when you submit a chat request; configuration, network, or model errors
   are then shown for that request.
2. Type any fitness question in the chat box, or click one of the **quick-start buttons**:
   - 🏃 **Workout** — beginner home workout routine
   - 🥗 **Nutrition** — healthy meal ideas
   - 💪 **Motivation** — stay-consistent tips
   - 📅 **Habits** — daily routine guidance
3. The assistant detects your intent and responds using the appropriate IBM Granite prompt.
   Mixed workout and nutrition requests are handled with both relevant prompt contexts.
   The app also provides a daily-inspiration quick start and a simple habit-tracking approach.
4. Every response includes a health disclaimer.
5. Use the **Clear chat** button in the sidebar to start a new conversation.

---

## Project Structure

```
Fitness Buddy/
├── app.py               # Streamlit chat UI — entry point
├── watsonx_client.py    # IBM watsonx.ai IAM auth + Chat API wrapper
├── prompts.py           # Fitness intent detection and system prompts
├── guardrails.py        # Input/output validation and disclaimer injection
├── .env                 # Your credentials (never committed)
├── .env.example         # Credential template — safe to share
├── requirements.txt     # Python dependencies (3 packages)
├── fitness-buddy-plan.md # Implementation plan
└── README.md            # This file
```

---

## IBM API Reference

| Item | Value |
|---|---|
| Model ID | `ibm/granite-4-h-small` |
| Region | `us-south` (Dallas) |
| Base URL | `https://us-south.ml.cloud.ibm.com` |
| Chat endpoint | `/ml/v1/text/chat?version=2024-10-09` |
| IAM token URL | `https://iam.cloud.ibm.com/identity/token` |
| Max output tokens | `1000` |
| Context window | 131,072 tokens |

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `WATSONX_API_KEY environment variable is not set` | Locally, ensure `.env` contains your API key; on Community Cloud, add it to app Secrets |
| `WATSONX_PROJECT_ID environment variable is not set` | Locally, ensure `.env` contains your project ID; on Community Cloud, add it to app Secrets |
| `WATSONX_API_URL must be an HTTPS URL` | Set `WATSONX_API_URL=https://us-south.ml.cloud.ibm.com` |
| `IAM token request failed (400)` | Your API key may be invalid or expired — regenerate it in IBM Cloud IAM |
| `Chat API request failed (403)` | Ensure your project has Watson Machine Learning associated (Step 2 note above) |
| `Chat API request failed (404)` | Verify `ibm/granite-4-h-small` is available in your region |
| App does not open in browser | Run `streamlit run app.py` and manually visit `http://localhost:8501` |
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` |

---

## Health Disclaimer

> ⚠️ **Important:** This app provides AI-generated fitness and nutrition information for
> educational purposes only. It is **not** a substitute for professional medical advice,
> diagnosis, or treatment. Always consult a qualified healthcare professional before
> starting any new fitness or nutrition program, especially if you have a pre-existing
> medical condition.

---

## AI Ethics and Governance

- Responses are generated by **IBM Granite**, a large language model trained by IBM.
- AI-generated content may contain inaccuracies or reflect biases present in training data.
- This app applies input guardrails to prevent off-topic and potentially harmful requests.
- No user data is stored, logged, or transmitted beyond the IBM watsonx.ai API call.
- Use this app as a starting point for general fitness guidance — not as authoritative medical advice.
- IBM's contractual protections related to indemnification apply when using IBM-provided foundation models.
