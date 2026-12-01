"""Claude client for triage summaries, with a hard timeout, no retries and cost caps.

Any problem (no key, timeout, API error, cap reached, refusal, unusable output) raises
ModelUnavailable with a short reason, and the caller posts the rule-based summary
instead (docs/adr/0004).
"""

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import anthropic

from .prompt import OUTPUT_SCHEMA, SYSTEM

MAX_TOKENS = 8000
# Triage must be quick: low effort keeps thinking short so the reply fits the timeout.
EFFORT = "low"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# US dollars per million tokens: (input, output). Cache writes cost 1.25x input,
# cache reads 0.1x input. Unknown models are priced as the most expensive listed here.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
_WORST_PRICE = max(PRICES.values())


class ModelUnavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class ModelResult:
    fields: dict[str, Any]
    model: str
    cost_usd: float
    latency_seconds: float
    input_tokens: int
    output_tokens: int


def price(model: str) -> tuple[float, float]:
    return PRICES.get(model, _WORST_PRICE)


def cost_usd(model: str, usage: Any) -> float:
    price_in, price_out = price(model)
    cache_write = getattr(usage, "cache_creation_input_tokens", None) or 0
    cache_read = getattr(usage, "cache_read_input_tokens", None) or 0
    total = (
        usage.input_tokens * price_in
        + cache_write * price_in * 1.25
        + cache_read * price_in * 0.1
        + usage.output_tokens * price_out
    )
    return total / 1_000_000


def worst_case_cost(model: str, prompt_chars: int) -> float:
    """Upper bound before the call: about 3 characters per token, full max_tokens."""
    price_in, price_out = price(model)
    return (prompt_chars / 3 * price_in + MAX_TOKENS * price_out) / 1_000_000


@dataclass
class CostTracker:
    incident_cap_usd: float
    daily_cap_usd: float
    by_incident: dict[str, float] = field(default_factory=dict)
    day: date | None = None
    today_usd: float = 0.0

    def _roll(self) -> None:
        today = datetime.now(UTC).date()
        if self.day != today:
            self.day = today
            self.today_usd = 0.0

    def check(self, incident: str, estimate: float) -> str | None:
        """Return a reason if this call would break a cap, else None."""
        self._roll()
        if self.by_incident.get(incident, 0.0) + estimate > self.incident_cap_usd:
            return "per-incident cost cap reached"
        if self.today_usd + estimate > self.daily_cap_usd:
            return "daily cost cap reached"
        return None

    def add(self, incident: str, amount: float) -> None:
        self._roll()
        self.by_incident[incident] = self.by_incident.get(incident, 0.0) + amount
        self.today_usd += amount


class Summarizer:
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
        costs: CostTracker,
        client: Any = None,
    ):
        self.model = model
        self.costs = costs
        self.client = client
        if self.client is None and api_key:
            self.client = anthropic.AsyncAnthropic(
                api_key=api_key, timeout=timeout_seconds, max_retries=0
            )

    async def summarize(self, prompt: str, incident: str) -> ModelResult:
        if self.client is None:
            raise ModelUnavailable("no API key")
        capped = self.costs.check(incident, worst_case_cost(self.model, len(prompt) + len(SYSTEM)))
        if capped:
            raise ModelUnavailable(capped)

        started = time.monotonic()
        try:
            response = await self.client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": EFFORT,
                    "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
                },
                # On a policy decline, the API retries on its default fallback model.
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APITimeoutError as exc:
            raise ModelUnavailable("model call timed out") from exc
        except anthropic.AuthenticationError as exc:
            raise ModelUnavailable("API key rejected") from exc
        except anthropic.RateLimitError as exc:
            raise ModelUnavailable("rate limited") from exc
        except anthropic.APIStatusError as exc:
            raise ModelUnavailable(f"API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelUnavailable("cannot reach the API") from exc
        latency = time.monotonic() - started

        served_by = getattr(response, "model", None) or self.model
        spent = cost_usd(served_by, response.usage)
        self.costs.add(incident, spent)

        if response.stop_reason == "refusal":
            raise ModelUnavailable("model declined the request")
        if response.stop_reason == "max_tokens":
            raise ModelUnavailable("model output was cut off")
        text = "".join(block.text for block in response.content if block.type == "text")
        try:
            fields = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ModelUnavailable("model output was not valid JSON") from exc
        if not isinstance(fields, dict) or not set(OUTPUT_SCHEMA["required"]) <= fields.keys():
            raise ModelUnavailable("model output was missing fields")

        return ModelResult(
            fields=fields,
            model=served_by,
            cost_usd=spent,
            latency_seconds=latency,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
