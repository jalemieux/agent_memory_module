import tempfile
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def storage_path(tmp_path):
    """Provides a temporary directory for memory storage."""
    return str(tmp_path / "memory_store")


@pytest.fixture
def mock_llm_client():
    """Returns a mock LLM client that can be configured per test."""
    responses = []

    def client(prompt: str) -> str:
        if responses:
            return responses.pop(0)
        return "[]"

    client.responses = responses
    return client


@pytest.fixture
def mock_confirmation_callback():
    """Returns a mock confirmation callback that approves everything."""
    calls = []

    def callback(action) -> bool:
        calls.append(action)
        return True

    callback.calls = calls
    return callback
