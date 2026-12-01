from pathlib import Path

import pytest
from triage.config import DEFAULT_MODEL, Settings


def test_defaults_with_empty_environment():
    settings = Settings.from_env({})
    assert settings.model == DEFAULT_MODEL
    assert settings.anthropic_api_key == ""
    assert settings.timeout_seconds == 20.0
    assert settings.incident_cap_usd == 0.50
    assert settings.daily_cap_usd == 5.00
    assert settings.runbooks_dir == Path("runbooks")


def test_reads_environment_and_strips_trailing_slashes():
    settings = Settings.from_env(
        {
            "PROMETHEUS_URL": "http://prom:9090/",
            "LOKI_URL": "http://loki:3100/",
            "TRIAGE_MODEL": "claude-sonnet-5-5",
            "TRIAGE_TIMEOUT_SECONDS": "12.5",
            "TRIAGE_COST_CAP_USD": "1",
            "TRIAGE_DAILY_CAP_USD": "10",
            "RUNBOOKS_DIR": "/srv/runbooks",
        }
    )
    assert settings.prometheus_url == "http://prom:9090"
    assert settings.loki_url == "http://loki:3100"
    assert settings.model == "claude-sonnet-5-5"
    assert settings.timeout_seconds == 12.5
    assert settings.incident_cap_usd == 1.0
    assert settings.daily_cap_usd == 10.0
    assert settings.runbooks_dir == Path("/srv/runbooks")


def test_blank_values_fall_back_to_defaults():
    settings = Settings.from_env({"TRIAGE_MODEL": "  ", "TRIAGE_COST_CAP_USD": ""})
    assert settings.model == DEFAULT_MODEL
    assert settings.incident_cap_usd == 0.50


@pytest.mark.parametrize("value", ["abc", "-1"])
def test_rejects_bad_numbers(value):
    with pytest.raises(ValueError, match="TRIAGE_COST_CAP_USD"):
        Settings.from_env({"TRIAGE_COST_CAP_USD": value})
