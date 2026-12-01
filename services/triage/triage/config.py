"""Settings, read from environment variables. Every value has a safe default."""

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "claude-opus-5-5"


def _float(env: dict[str, str], name: str, default: float) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc
    if value < 0:
        raise ValueError(f"{name} must not be negative, got {raw!r}")
    return value


def _str(env: dict[str, str], name: str, default: str = "") -> str:
    return env.get(name, "").strip() or default


@dataclass(frozen=True)
class Settings:
    prometheus_url: str = "http://prometheus:9090"
    loki_url: str = "http://loki:3100"
    runbooks_dir: Path = Path("runbooks")
    anthropic_api_key: str = ""
    model: str = DEFAULT_MODEL
    timeout_seconds: float = 20.0
    incident_cap_usd: float = 0.50
    daily_cap_usd: float = 5.00
    slack_webhook_url: str = ""
    discord_webhook_url: str = ""
    log_lookback_minutes: int = 30

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ if env is None else env)
        return cls(
            prometheus_url=_str(env, "PROMETHEUS_URL", cls.prometheus_url).rstrip("/"),
            loki_url=_str(env, "LOKI_URL", cls.loki_url).rstrip("/"),
            runbooks_dir=Path(_str(env, "RUNBOOKS_DIR", str(cls.runbooks_dir))),
            anthropic_api_key=_str(env, "ANTHROPIC_API_KEY"),
            model=_str(env, "TRIAGE_MODEL", DEFAULT_MODEL),
            timeout_seconds=_float(env, "TRIAGE_TIMEOUT_SECONDS", cls.timeout_seconds),
            incident_cap_usd=_float(env, "TRIAGE_COST_CAP_USD", cls.incident_cap_usd),
            daily_cap_usd=_float(env, "TRIAGE_DAILY_CAP_USD", cls.daily_cap_usd),
            slack_webhook_url=_str(env, "SLACK_WEBHOOK_URL"),
            discord_webhook_url=_str(env, "DISCORD_WEBHOOK_URL"),
        )
