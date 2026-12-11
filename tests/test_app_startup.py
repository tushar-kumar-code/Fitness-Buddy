"""Tests for app startup and chat-time IBM configuration errors."""

import os
from pathlib import Path
import sys
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import watsonx_client


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_homepage_loads_without_model_check_and_surfaces_chat_errors(monkeypatch):
    check_model = Mock(side_effect=RuntimeError("model unavailable"))
    chat = Mock(
        side_effect=EnvironmentError("WATSONX_API_KEY is not set or is empty.")
    )
    monkeypatch.setattr(watsonx_client, "check_model", check_model)
    monkeypatch.setattr(watsonx_client, "chat", chat)

    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert not app.error
    assert check_model.call_count == 0

    app.chat_input[0].set_value("Give me a beginner home workout.")
    app.run()

    assert not app.exception
    assert any(
        "Configuration error: WATSONX_API_KEY" in item.value
        for item in app.error
    )
    assert chat.call_count == 1
    assert check_model.call_count == 0
