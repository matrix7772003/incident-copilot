"""The triage summary posted for every alert, whichever path produced it."""

from dataclasses import dataclass, field


@dataclass
class Summary:
    alert: str
    severity: str
    status: str
    source: str  # "ai" or "rule-based"
    headline: str
    impact: str
    likely_cause: str
    evidence: list[str] = field(default_factory=list)
    next_checks: list[str] = field(default_factory=list)
    confidence: str = ""
    runbook: str = ""
    model: str = ""
    fallback_reason: str = ""
    cost_usd: float = 0.0
    latency_seconds: float = 0.0

    @property
    def label(self) -> str:
        if self.source == "ai":
            return f"AI-drafted ({self.model}). Check the evidence before acting."
        return f"Rule-based summary (model unavailable: {self.fallback_reason})."
