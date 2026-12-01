import asyncio
import json

import anthropic
import httpx2
import pytest
from conftest import FakeAnthropic, fake_response
from triage.llm import (
    FALLBACK_BETA,
    MAX_TOKENS,
    CostTracker,
    ModelUnavailable,
    Summarizer,
    cost_usd,
    price,
    worst_case_cost,
)

GOOD_FIELDS = {
    "headline": "checkout-api is returning 5xx on /checkout",
    "impact": "4% of requests failing; fast burn",
    "likely_cause": "payment provider timeouts",
    "evidence": ["error ratio 0.043", "log: payment provider timeout x2"],
    "next_checks": ["a", "b", "c"],
    "confidence": "medium",
}


def summarizer(client, incident_cap=0.50, daily_cap=5.00) -> Summarizer:
    return Summarizer(
        api_key="unused",
        model="claude-opus-5-5",
        timeout_seconds=20,
        costs=CostTracker(incident_cap, daily_cap),
        client=client,
    )


def run(s: Summarizer, incident: str = "group-1"):
    return asyncio.run(s.summarize("Triage this alert.", incident))


def reason_for(s: Summarizer) -> str:
    with pytest.raises(ModelUnavailable) as caught:
        run(s)
    return caught.value.reason


def test_success_returns_fields_and_cost():
    client = FakeAnthropic(result=fake_response(json.dumps(GOOD_FIELDS)))
    s = summarizer(client)
    result = run(s)
    assert result.fields == GOOD_FIELDS
    assert result.model == "claude-opus-5-5"
    # 6000 input at $4/M + 900 output at $20/M
    assert result.cost_usd == pytest.approx(0.024 + 0.018)
    assert s.costs.today_usd == pytest.approx(result.cost_usd)


def test_request_shape():
    client = FakeAnthropic(result=fake_response(json.dumps(GOOD_FIELDS)))
    run(summarizer(client))
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["max_tokens"] == MAX_TOKENS
    assert call["betas"] == [FALLBACK_BETA]
    assert call["fallbacks"] == "default"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in call  # adaptive by default; disabling is rejected on this model


def test_no_api_key_means_no_client():
    s = Summarizer(api_key="", model="m", timeout_seconds=1, costs=CostTracker(1, 1))
    assert reason_for(s) == "no API key"


def test_timeout():
    error = anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.test"))
    assert reason_for(summarizer(FakeAnthropic(error=error))) == "model call timed out"


def test_api_error():
    response = httpx2.Response(529, request=httpx2.Request("POST", "https://api.test"))
    error = anthropic.APIStatusError("overloaded", response=response, body=None)
    assert reason_for(summarizer(FakeAnthropic(error=error))) == "API error 529"


def test_refusal_is_charged_and_falls_back():
    s = summarizer(FakeAnthropic(result=fake_response("", stop_reason="refusal")))
    assert reason_for(s) == "model declined the request"
    assert s.costs.today_usd > 0


@pytest.mark.parametrize(
    ("text", "stop_reason", "reason"),
    [
        ("{", "max_tokens", "model output was cut off"),
        ("not json", "end_turn", "model output was not valid JSON"),
        ('{"headline": "x"}', "end_turn", "model output was missing fields"),
    ],
)
def test_unusable_output(text, stop_reason, reason):
    s = summarizer(FakeAnthropic(result=fake_response(text, stop_reason=stop_reason)))
    assert reason_for(s) == reason


def test_incident_cap_blocks_before_calling():
    client = FakeAnthropic(result=fake_response(json.dumps(GOOD_FIELDS)))
    s = summarizer(client, incident_cap=0.01)
    assert reason_for(s) == "per-incident cost cap reached"
    assert client.calls == []


def test_daily_cap_counts_across_incidents():
    client = FakeAnthropic(result=fake_response(json.dumps(GOOD_FIELDS)))
    s = summarizer(client, incident_cap=1.0, daily_cap=0.24)
    # Each call spends $0.042 and is allowed only if spent + worst case (about $0.162) fits.
    run(s, "a")  # 0.000 + 0.162 fits
    run(s, "b")  # 0.042 + 0.162 fits
    with pytest.raises(ModelUnavailable, match="daily cost cap"):
        run(s, "c")


def test_pricing_helpers():
    assert price("claude-haiku-5-5") == (0.10, 0.50)
    assert price("some-future-model") == (5.00, 25.00)  # priced as the most expensive known
    usage = fake_response("").usage
    usage.cache_read_input_tokens = 1_000_000
    assert cost_usd("claude-opus-5-5", usage) == pytest.approx(0.024 + 0.018 + 0.4)
    assert worst_case_cost("claude-opus-5-5", 3000) == pytest.approx(0.004 + 0.16)
