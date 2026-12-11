"""Unit tests for the watsonx.ai client using mocked HTTP requests only."""

import os
import sys
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Prevent imports in this test module from loading a real local .env file.
with patch("dotenv.load_dotenv"):
    import watsonx_client


TEST_API_KEY = "unit-test-api-key"
TEST_ACCESS_TOKEN = "unit-test-access-token"
TEST_PROJECT_ID = "unit-test-project-id"


@pytest.fixture(autouse=True)
def clear_token_cache():
    watsonx_client._token_cache.update(
        {"access_token": None, "expires_at": 0}
    )
    yield
    watsonx_client._token_cache.update(
        {"access_token": None, "expires_at": 0}
    )


def _http_response(status_code=200, json_data=None, text=""):
    response = Mock(status_code=status_code, text=text)
    response.json.return_value = json_data
    return response


def _set_credentials(monkeypatch, *, include_project=True):
    monkeypatch.setenv("WATSONX_API_KEY", TEST_API_KEY)
    if include_project:
        monkeypatch.setenv("WATSONX_PROJECT_ID", TEST_PROJECT_ID)


def test_iam_authentication_success(monkeypatch):
    _set_credentials(monkeypatch)
    post = Mock(
        return_value=_http_response(
            json_data={
                "access_token": TEST_ACCESS_TOKEN,
                "expires_in": 3600,
            }
        )
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    token = watsonx_client._get_iam_token()

    assert token == TEST_ACCESS_TOKEN
    post.assert_called_once()
    request = post.call_args
    assert request.args[0] == watsonx_client.IAM_TOKEN_URL
    assert request.kwargs["headers"]["Content-Type"] == (
        "application/x-www-form-urlencoded"
    )
    assert request.kwargs["data"]["grant_type"] == (
        "urn:ibm:params:oauth:grant-type:apikey"
    )
    assert request.kwargs["data"]["apikey"] == TEST_API_KEY
    assert request.kwargs["timeout"] == 30


def test_iam_authentication_failure(monkeypatch):
    _set_credentials(monkeypatch)
    post = Mock(
        return_value=_http_response(
            status_code=401,
            text="mock IAM authentication failure",
        )
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="IAM token request failed \\(401\\)"):
        watsonx_client._get_iam_token()
    assert watsonx_client._token_cache["access_token"] is None


def test_granite_chat_success(monkeypatch):
    _set_credentials(monkeypatch)
    post = Mock(
        side_effect=[
            _http_response(
                json_data={
                    "access_token": TEST_ACCESS_TOKEN,
                    "expires_in": 3600,
                }
            ),
            _http_response(
                json_data={
                    "choices": [{"message": {"content": "Mock Granite reply"}}]
                }
            ),
        ]
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)
    messages = [{"role": "user", "content": "Give me a simple workout."}]

    reply = watsonx_client.chat(messages)

    assert reply == "Mock Granite reply"
    assert post.call_count == 2
    chat_request = post.call_args_list[1]
    assert chat_request.args[0] == (
        "https://us-south.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-10-09"
    )
    assert chat_request.kwargs["headers"]["Authorization"] == (
        f"Bearer {TEST_ACCESS_TOKEN}"
    )
    assert chat_request.kwargs["json"] == {
        "model_id": "ibm/granite-4-h-small",
        "project_id": TEST_PROJECT_ID,
        "messages": messages,
        "max_tokens": 1000,
    }
    assert chat_request.kwargs["timeout"] == 60


@pytest.mark.parametrize(
    "malformed_response",
    [
        pytest.param([], id="unexpected-root-type"),
        pytest.param({"choices": []}, id="missing-choice"),
        pytest.param(
            {"choices": [{"message": {"content": ["not", "text"]}}]},
            id="non-string-content",
        ),
    ],
)
def test_granite_chat_rejects_malformed_response(
    monkeypatch, malformed_response
):
    _set_credentials(monkeypatch)
    post = Mock(
        side_effect=[
            _http_response(
                json_data={
                    "access_token": TEST_ACCESS_TOKEN,
                    "expires_in": 3600,
                }
            ),
            _http_response(json_data=malformed_response),
        ]
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="Unexpected response structure"):
        watsonx_client.chat([{"role": "user", "content": "Hello."}])


def test_granite_chat_rejects_invalid_json(monkeypatch):
    _set_credentials(monkeypatch)
    malformed_json = _http_response()
    malformed_json.json.side_effect = ValueError("mock invalid JSON")
    post = Mock(
        side_effect=[
            _http_response(
                json_data={
                    "access_token": TEST_ACCESS_TOKEN,
                    "expires_in": 3600,
                }
            ),
            malformed_json,
        ]
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="Invalid JSON"):
        watsonx_client.chat([{"role": "user", "content": "Hello."}])


def test_chat_api_failure_does_not_include_response_body(monkeypatch):
    _set_credentials(monkeypatch)
    post = Mock(
        side_effect=[
            _http_response(
                json_data={
                    "access_token": TEST_ACCESS_TOKEN,
                    "expires_in": 3600,
                }
            ),
            _http_response(
                status_code=500,
                text=f"mock failure containing {TEST_ACCESS_TOKEN}",
            ),
        ]
    )
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="Chat API request failed \\(500\\)") as exc:
        watsonx_client.chat([{"role": "user", "content": "Hello."}])

    assert TEST_ACCESS_TOKEN not in str(exc.value)
    assert "mock failure" not in str(exc.value)


def test_network_failure_is_propagated(monkeypatch):
    _set_credentials(monkeypatch)
    post = Mock(side_effect=watsonx_client.requests.ConnectionError(
        "mock network unavailable"
    ))
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="network error \\(ConnectionError\\)"):
        watsonx_client.chat([{"role": "user", "content": "Hello."}])


@pytest.mark.parametrize(
    "iam_response",
    [
        pytest.param([], id="unexpected-root-type"),
        pytest.param({"expires_in": 3600}, id="missing-access-token"),
        pytest.param(
            {"access_token": TEST_ACCESS_TOKEN, "expires_in": "one hour"},
            id="invalid-expiration",
        ),
    ],
)
def test_iam_authentication_rejects_malformed_response(monkeypatch, iam_response):
    _set_credentials(monkeypatch)
    post = Mock(return_value=_http_response(json_data=iam_response))
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(RuntimeError, match="Unexpected response structure"):
        watsonx_client._get_iam_token()

    assert watsonx_client._token_cache["access_token"] is None


def test_missing_api_key_fails_before_network_request(monkeypatch):
    monkeypatch.delenv("WATSONX_API_KEY", raising=False)
    monkeypatch.setenv("WATSONX_PROJECT_ID", TEST_PROJECT_ID)
    post = Mock()
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(EnvironmentError, match="WATSONX_API_KEY"):
        watsonx_client._get_iam_token()

    post.assert_not_called()


def test_missing_project_id_fails_before_network_request(monkeypatch):
    monkeypatch.setenv("WATSONX_API_KEY", TEST_API_KEY)
    monkeypatch.delenv("WATSONX_PROJECT_ID", raising=False)
    post = Mock()
    monkeypatch.setattr(watsonx_client.requests, "post", post)

    with pytest.raises(EnvironmentError, match="WATSONX_PROJECT_ID"):
        watsonx_client.chat([{"role": "user", "content": "Hello."}])

    post.assert_not_called()


def test_watsonx_configuration_reads_environment(monkeypatch):
    import importlib

    with monkeypatch.context() as config:
        config.setenv("WATSONX_REGION", "eu-de")
        config.setenv("WATSONX_API_URL", "https://eu-de.ml.cloud.ibm.com/")
        config.setenv("WATSONX_MODEL_ID", "ibm/granite-test-model")
        with patch("dotenv.load_dotenv"):
            importlib.reload(watsonx_client)

        assert watsonx_client.REGION == "eu-de"
        assert watsonx_client.BASE_URL == "https://eu-de.ml.cloud.ibm.com"
        assert watsonx_client.MODEL_ID == "ibm/granite-test-model"
        assert watsonx_client.CHAT_ENDPOINT == (
            "https://eu-de.ml.cloud.ibm.com/ml/v1/text/chat?version=2024-10-09"
        )

    with patch("dotenv.load_dotenv"):
        importlib.reload(watsonx_client)


def test_dotenv_loading_uses_project_file_and_preserves_process_values(
    monkeypatch, tmp_path
):
    from dotenv.main import load_dotenv as real_load_dotenv

    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        "WATSONX_API_KEY=file-api-key\n"
        "WATSONX_PROJECT_ID=file-project-id\n"
        "WATSONX_REGION=eu-de\n"
        "WATSONX_API_URL=https://eu-de.ml.cloud.ibm.com\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(watsonx_client, "load_dotenv", real_load_dotenv)
    monkeypatch.setenv("WATSONX_API_KEY", "process-api-key")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "")
    monkeypatch.delenv("WATSONX_REGION", raising=False)
    monkeypatch.delenv("WATSONX_API_URL", raising=False)
    monkeypatch.delenv("WATSONX_MODEL_ID", raising=False)

    watsonx_client._load_environment(dotenv_file)

    assert os.environ["WATSONX_API_KEY"] == "process-api-key"
    assert os.environ["WATSONX_PROJECT_ID"] == "file-project-id"
    assert os.environ["WATSONX_REGION"] == "eu-de"
    assert os.environ["WATSONX_API_URL"] == "https://eu-de.ml.cloud.ibm.com"
