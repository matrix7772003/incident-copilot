import json
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from triage.alerts import WebhookPayload
from triage.runbooks import load_all

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
SLACK_URL = "https://slack.test/hook"
DISCORD_URL = "https://discord.test/hook"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class FakeBackends:
    """MockTransport handler for Prometheus, Loki and the chat webhooks."""

    def __init__(self, prometheus_status: int = 200, loki_status: int = 200):
        self.prometheus_status = prometheus_status
        self.loki_status = loki_status
        self.posts: list[tuple[str, dict]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if request.url.path == "/api/v1/query":
            if self.prometheus_status != 200:
                return httpx2.Response(self.prometheus_status, text="unavailable")
            query = request.url.params["query"]
            name = "prometheus_by_route.json" if "by (" in query else "prometheus_error_ratio.json"
            return httpx2.Response(200, json=fixture(name))
        if request.url.path == "/loki/api/v1/query_range":
            if self.loki_status != 200:
                return httpx2.Response(self.loki_status, text="unavailable")
            return httpx2.Response(200, json=fixture("loki_errors.json"))
        if url in (SLACK_URL, DISCORD_URL):
            self.posts.append((url, json.loads(request.content)))
            return httpx2.Response(200, text="ok")
        return httpx2.Response(404, text="not found")


@pytest.fixture
def backends() -> FakeBackends:
    return FakeBackends()


@pytest.fixture
def runbooks():
    return load_all(ROOT / "runbooks")


@pytest.fixture
def payload() -> WebhookPayload:
    return WebhookPayload.model_validate(fixture("alertmanager_firing.json"))


def fake_response(text: str, stop_reason: str = "end_turn", model: str = "claude-opus-5-5"):
    return SimpleNamespace(
        model=model,
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=6000,
            output_tokens=900,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=0,
        ),
    )


class FakeAnthropic:
    """Stands in for AsyncAnthropic: records the request, returns or raises a set result."""

    def __init__(self, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result
