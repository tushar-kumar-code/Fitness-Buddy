"""
watsonx_client.py
IBM watsonx.ai Chat API wrapper for Fitness Buddy.

Handles:
- IAM authentication (token fetch + automatic refresh)
- Chat API calls using ibm/granite-4-h-small
- Model availability check on startup
"""

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL_ID = "ibm/granite-4-h-small"
BASE_URL = "https://us-south.ml.cloud.ibm.com"
CHAT_ENDPOINT = f"{BASE_URL}/ml/v1/text/chat?version=2024-10-09"
IAM_TOKEN_URL = "https://iam.cloud.ibm.com/identity/token"
MAX_TOKENS = 1000

# Token cache: (access_token, expiry_timestamp)
_token_cache: dict = {"access_token": None, "expires_at": 0}


# ---------------------------------------------------------------------------
# Private: IAM authentication
# ---------------------------------------------------------------------------

def _get_iam_token() -> str:
    """
    Return a valid IAM bearer token, fetching or refreshing as needed.
    Tokens are cached and re-fetched 60 seconds before expiry.
    """
    now = time.time()

    # Return cached token if still valid (with 60 s buffer)
    if _token_cache["access_token"] and now < _token_cache["expires_at"] - 60:
        return _token_cache["access_token"]

    api_key = os.environ.get("WATSONX_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "WATSONX_API_KEY environment variable is not set. "
            "Copy .env.example to .env and add your IBM Cloud API key."
        )

    response = requests.post(
        IAM_TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
            "apikey": api_key,
        },
        timeout=30,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"IAM token request failed ({response.status_code})."
        )

    data = response.json()
    _token_cache["access_token"] = data["access_token"]
    # expires_in is in seconds; default to 3600 if absent
    _token_cache["expires_at"] = now + data.get("expires_in", 3600)

    return _token_cache["access_token"]


def _get_headers() -> dict:
    """Return Authorization and Content-Type headers for the Chat API."""
    return {
        "Authorization": f"Bearer {_get_iam_token()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


# ---------------------------------------------------------------------------
# Public: Chat API
# ---------------------------------------------------------------------------

def chat(messages: list) -> str:
    """
    Send a list of messages to ibm/granite-4-h-small and return the reply.

    Args:
        messages: List of dicts with keys "role" ("system"/"user"/"assistant")
                  and "content" (str).

    Returns:
        The model's reply as a plain string.

    Raises:
        EnvironmentError: If required environment variables are missing.
        RuntimeError: If the API returns an error response.
    """
    project_id = os.environ.get("WATSONX_PROJECT_ID")
    if not project_id:
        raise EnvironmentError(
            "WATSONX_PROJECT_ID environment variable is not set. "
            "Copy .env.example to .env and add your watsonx.ai project ID."
        )

    payload = {
        "model_id": MODEL_ID,
        "project_id": project_id,
        "messages": messages,
        "max_tokens": MAX_TOKENS,
    }

    response = requests.post(
        CHAT_ENDPOINT,
        headers=_get_headers(),
        json=payload,
        timeout=60,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Chat API request failed ({response.status_code})."
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("Invalid JSON response from Chat API.") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Unexpected response structure from Chat API.") from exc

    if not isinstance(content, str):
        raise RuntimeError("Unexpected response structure from Chat API.")

    return content


# ---------------------------------------------------------------------------
# Public: Model availability check
# ---------------------------------------------------------------------------

def check_model() -> bool:
    """
    Verify that ibm/granite-4-h-small is reachable with the given credentials.

    Returns:
        True if the model responds successfully.

    Raises:
        EnvironmentError: If credentials are missing.
        RuntimeError: If the model is unavailable or returns an error.
                      The error message always includes the model ID so the
                      caller can surface it — the model is never silently swapped.
    """
    probe = [{"role": "user", "content": "hi"}]

    try:
        reply = chat(probe)
    except RuntimeError as exc:
        raise RuntimeError(
            f"Model '{MODEL_ID}' is not available or returned an error: {exc}"
        ) from exc

    if not reply:
        raise RuntimeError(
            f"Model '{MODEL_ID}' returned an empty response during availability check."
        )

    return True
