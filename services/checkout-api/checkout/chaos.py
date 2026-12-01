"""Failure injection for the demo. Set through the internal /_chaos endpoint.

Only business routes are affected; /health, /metrics and /_chaos itself never are.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, Field


class ChaosSettings(BaseModel):
    error_share: float = Field(0.0, ge=0.0, le=1.0, description="Share of requests that fail")
    delay_ms: int = Field(0, ge=0, le=10_000, description="Extra delay added to slow requests")
    delay_share: float = Field(0.0, ge=0.0, le=1.0, description="Share of requests slowed down")


@dataclass
class Chaos:
    settings: ChaosSettings = field(default_factory=ChaosSettings)
    roll: Callable[[], float] = random.random

    def set(self, settings: ChaosSettings) -> None:
        self.settings = settings

    def reset(self) -> None:
        self.settings = ChaosSettings()

    def delay_seconds(self) -> float:
        s = self.settings
        if s.delay_ms and s.delay_share and self.roll() < s.delay_share:
            return s.delay_ms / 1000
        return 0.0

    def should_fail(self) -> bool:
        s = self.settings
        return bool(s.error_share) and self.roll() < s.error_share
