import os
from collections.abc import Generator
from typing import Any
from unittest.mock import patch

import pytest
from ac_cdd_core.utils import check_api_key


@pytest.fixture  # type: ignore[untyped-decorator]
def clean_env() -> Generator[None, None, None]:
    """Fixture to clear API keys from environment."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("GOOGLE_API_KEY", None)
        os.environ.pop("OPENROUTER_API_KEY", None)
        yield


def test_check_api_key_google_set(clean_env: Any) -> None:
    """Scenario 1: GOOGLE_API_KEY is set. Expect True."""
    with (
        patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}),
        patch("ac_cdd_core.utils.load_dotenv"),
    ):
        assert check_api_key() is True


def test_check_api_key_openrouter_set(clean_env: Any) -> None:
    """Scenario 2: OPENROUTER_API_KEY is set. Expect True."""
    with (
        patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}),
        patch("ac_cdd_core.utils.load_dotenv"),
    ):
        assert check_api_key() is True


def test_check_api_key_both_set(clean_env: Any) -> None:
    """Scenario 3: Both keys are set. Expect True."""
    with (
        patch.dict(
            os.environ, {"GOOGLE_API_KEY": "google-key", "OPENROUTER_API_KEY": "openrouter-key"}
        ),
        patch("ac_cdd_core.utils.load_dotenv"),
    ):
        assert check_api_key() is True


def test_check_api_key_none_set(clean_env: Any, caplog: pytest.LogCaptureFixture) -> None:
    """Scenario 4: Neither key is set. Expect False and verify warning log."""
    with patch("ac_cdd_core.utils.load_dotenv"):
        assert check_api_key() is False
        assert "API Key not found!" in caplog.text
        assert "GOOGLE_API_KEY or OPENROUTER_API_KEY" in caplog.text
