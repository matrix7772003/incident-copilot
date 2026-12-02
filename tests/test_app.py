"""End to end: webhook in, evidence gathered, summary posted, using fakes for every backend."""

import json

import httpx2
from conftest import DISCORD_URL, ROOT, SLACK_URL, FakeAnthropic, fake_response, fixture
from fastapi.testclient import TestClient
from triage.app import create_app
from triage.config import Settings
from triage.llm import CostTracker, Summarizer

AI_FIELDS = {
    "headline": "checkout-api is failing on /checkout",
    "impact": "4% of requests failing",
    "likely_cause": "payment provider timeouts <script>alert(1)</script>",
    "evidence": ["error ratio 0.043"],
    "next_checks": ["one", "two", "three", "four"],
    "confidence": "medium",
}


def make_client(backends, summarizer=None, api_key="") -> TestClient:
    settings = Settings(
        prometheus_url="http://prom",
        loki_url="http://loki",
        runbooks_dir=ROOT / "runbooks",
        anthropic_api_key=api_key,
        slack_webhook_url=SLACK_URL,
        discord_webhook_url=DISCORD_URL,
    )
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(backends))
    return TestClient(create_app(settings, http=http, summarizer=summarizer))


def test_without_api_key_posts_rule_based_summary(backends):
    with make_client(backends) as client:
        response = client.post("/alertmanager", json=fixture("alertmanager_firing.json"))
        assert response.status_code == 202
        assert response.json() == {"accepted": 1}
        assert [url for url, _ in backends.posts] == [SLACK_URL, DISCORD_URL]
        slack_text = backends.posts[0][1]["text"]
        assert "Rule-based summary (model unavailable: no API key)" in slack_text
        assert "jane@example.com" not in json.dumps(backends.posts)

        metrics = client.get("/metrics").text
        assert 'triage_summaries_total{source="rule-based"} 1.0' in metrics
        assert 'triage_model_calls_total{outcome="no_key"} 1.0' in metrics


def test_ai_summary_path(backends):
    fake = FakeAnthropic(result=fake_response(json.dumps(AI_FIELDS)))
    summarizer = Summarizer(
        api_key="unused",
        model="claude-opus-5-5",
        timeout_seconds=20,
        costs=CostTracker(0.5, 5.0),
        client=fake,
    )
    with make_client(backends, summarizer=summarizer) as client:
        client.post("/alertmanager", json=fixture("alertmanager_firing.json"))
        prompt_sent = fake.calls[0]["messages"][0]["content"]
        assert "payment provider timeout" in prompt_sent
        assert "jane@example.com" not in prompt_sent

        slack_text = backends.posts[0][1]["text"]
        assert "AI-drafted (claude-opus-5-5)" in slack_text
        assert "4. four" not in slack_text  # next checks capped at three

        page = client.get("/").text
        assert "<script>" not in page and "&lt;script&gt;" in page

        metrics = client.get("/metrics").text
        assert 'triage_model_calls_total{outcome="ok"} 1.0' in metrics
        assert "triage_model_cost_usd_total 0.042" in metrics


def test_resolved_alert_posts_short_notice(backends):
    payload = fixture("alertmanager_firing.json")
    payload["status"] = "resolved"
    payload["alerts"][0]["status"] = "resolved"
    with make_client(backends) as client:
        client.post("/alertmanager", json=payload)
        assert backends.posts[0][1] == {"text": "Resolved: CheckoutApiHighErrorRate"}
        assert client.get("/").text.count("<article>") == 0


def test_health_and_empty_page(backends):
    with make_client(backends) as client:
        assert client.get("/healthz").json() == {"status": "ok", "runbooks": 2}
        assert "No alerts triaged yet." in client.get("/").text


def test_rejects_malformed_payload(backends):
    with make_client(backends) as client:
        assert client.post("/alertmanager", json={"alerts": "nope"}).status_code == 422


def test_metrics_exist_at_zero_before_any_alert(backends):
    """Dashboards need series from the start, not after the first event."""
    with make_client(backends) as client:
        metrics = client.get("/metrics").text
    for line in (
        'triage_alerts_total{status="firing"} 0.0',
        'triage_summaries_total{source="ai"} 0.0',
        'triage_model_calls_total{outcome="timeout"} 0.0',
        'triage_model_tokens_total{kind="output"} 0.0',
    ):
        assert line in metrics


def test_page_is_styled_and_labels_the_summary_source(backends):
    with make_client(backends) as client:
        client.post("/alertmanager", json=fixture("alertmanager_firing.json"))
        page = client.get("/").text
    assert "<style>" in page
    assert "<span class='badge rule'>Rule-based</span>" in page
    assert "<h2 class='page'>[PAGE] CheckoutApiHighErrorRate</h2>" in page
    assert "Runbook: runbooks/checkout-api-availability.md" in page
    assert page.count("<article>") == 1
