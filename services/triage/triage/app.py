"""HTTP service: Alertmanager webhook in, triage summaries out.

Run with: uvicorn triage.app:app --host 0.0.0.0 --port 8080
"""

import html
import logging
from collections import deque
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from fastapi import BackgroundTasks, FastAPI, Response
from fastapi.responses import HTMLResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

from . import context, fallback, notify, prompt
from .alerts import Alert, WebhookPayload, incident_key
from .config import Settings
from .llm import CostTracker, ModelUnavailable, Summarizer
from .runbooks import Runbook, load_all
from .summary import Summary

log = logging.getLogger("triage")

RECENT_LIMIT = 50


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.alerts = Counter(
            "triage_alerts", "Alerts received", ["status"], registry=self.registry
        )
        self.summaries = Counter(
            "triage_summaries", "Summaries produced", ["source"], registry=self.registry
        )
        self.model_calls = Counter(
            "triage_model_calls", "Model call outcomes", ["outcome"], registry=self.registry
        )
        self.model_latency = Histogram(
            "triage_model_latency_seconds",
            "Model call latency",
            buckets=(1, 2, 5, 10, 15, 20, 30, 60),
            registry=self.registry,
        )
        self.model_cost = Counter(
            "triage_model_cost_usd", "Estimated model spend in US dollars", registry=self.registry
        )
        self.model_tokens = Counter(
            "triage_model_tokens", "Model tokens used", ["kind"], registry=self.registry
        )
        # Export every known label value at 0 from the start, so dashboards and rate()
        # see a series before the first event instead of "No data".
        for status in ("firing", "resolved"):
            self.alerts.labels(status=status)
        for source in ("ai", "rule-based"):
            self.summaries.labels(source=source)
        for outcome in ("ok", "no_key", "timeout", "capped", "refused", "error"):
            self.model_calls.labels(outcome=outcome)
        for kind in ("input", "output"):
            self.model_tokens.labels(kind=kind)


class Triager:
    def __init__(
        self,
        settings: Settings,
        http: httpx2.AsyncClient,
        summarizer: Summarizer,
        runbooks: dict[str, Runbook],
        metrics: Metrics,
    ):
        self.settings = settings
        self.http = http
        self.summarizer = summarizer
        self.runbooks = runbooks
        self.metrics = metrics
        self.recent: deque[Summary] = deque(maxlen=RECENT_LIMIT)

    async def handle(self, payload: WebhookPayload, alert: Alert) -> Summary | None:
        self.metrics.alerts.labels(status=alert.status).inc()
        if not alert.firing:
            await notify.send_resolved(
                self.http,
                alert.name,
                self.settings.slack_webhook_url,
                self.settings.discord_webhook_url,
            )
            return None

        runbook = self.runbooks.get(alert.name)
        evidence = await context.gather(
            self.http,
            runbook,
            self.settings.prometheus_url,
            self.settings.loki_url,
            self.settings.log_lookback_minutes,
        )

        try:
            result = await self.summarizer.summarize(
                prompt.build(alert, runbook, evidence), incident_key(payload, alert)
            )
        except ModelUnavailable as exc:
            self.metrics.model_calls.labels(outcome=_outcome(exc.reason)).inc()
            summary = fallback.build(alert, runbook, evidence, exc.reason)
        else:
            self.metrics.model_calls.labels(outcome="ok").inc()
            self.metrics.model_latency.observe(result.latency_seconds)
            self.metrics.model_cost.inc(result.cost_usd)
            self.metrics.model_tokens.labels(kind="input").inc(result.input_tokens)
            self.metrics.model_tokens.labels(kind="output").inc(result.output_tokens)
            summary = _from_model(alert, runbook, result.fields)
            summary.model = result.model
            summary.cost_usd = result.cost_usd
            summary.latency_seconds = result.latency_seconds

        self.metrics.summaries.labels(source=summary.source).inc()
        self.recent.appendleft(summary)
        await notify.send(
            self.http, summary, self.settings.slack_webhook_url, self.settings.discord_webhook_url
        )
        log.info(
            "triaged alert=%s source=%s reason=%s cost_usd=%.4f",
            summary.alert,
            summary.source,
            summary.fallback_reason or "-",
            summary.cost_usd,
        )
        return summary


def _outcome(reason: str) -> str:
    if "no API key" in reason:
        return "no_key"
    if "timed out" in reason:
        return "timeout"
    if "cap" in reason:
        return "capped"
    if "declined" in reason:
        return "refused"
    return "error"


def _from_model(alert: Alert, runbook: Runbook | None, fields: dict[str, Any]) -> Summary:
    def text_list(value: Any, limit: int) -> list[str]:
        return [str(item) for item in value][:limit] if isinstance(value, list) else []

    return Summary(
        alert=alert.name,
        severity=alert.severity,
        status=alert.status,
        source="ai",
        headline=str(fields["headline"]),
        impact=str(fields["impact"]),
        likely_cause=str(fields["likely_cause"]),
        evidence=text_list(fields["evidence"], 5),
        next_checks=text_list(fields["next_checks"], 3),
        confidence=str(fields["confidence"]),
        runbook=runbook.link if runbook else "",
    )


def render_page(summaries: list[Summary]) -> str:
    def e(text: str) -> str:
        return html.escape(text, quote=True)

    cards = []
    for s in summaries:
        evidence = "".join(f"<li>{e(item)}</li>" for item in s.evidence)
        checks = "".join(f"<li>{e(item)}</li>" for item in s.next_checks)
        cards.append(
            f"<article><h2>[{e(s.severity.upper())}] {e(s.alert)}</h2>"
            f"<p><strong>{e(s.headline)}</strong></p>"
            f"<p>Impact: {e(s.impact)}</p><p>Likely cause: {e(s.likely_cause)}</p>"
            f"<h3>Evidence</h3><ul>{evidence}</ul><h3>Next checks</h3><ol>{checks}</ol>"
            f"<p>Runbook: {e(s.runbook) or 'none'}</p><p><em>{e(s.label)}</em></p></article>"
        )
    body = "".join(cards) or "<p>No alerts triaged yet.</p>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Triage</title>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'></head>"
        f"<body><h1>Recent triage summaries</h1>{body}</body></html>"
    )


def create_app(
    settings: Settings | None = None,
    http: httpx2.AsyncClient | None = None,
    summarizer: Summarizer | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    metrics = Metrics()
    state: dict[str, Triager] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        client = http or httpx2.AsyncClient(timeout=10.0)
        model = summarizer or Summarizer(
            api_key=settings.anthropic_api_key,
            model=settings.model,
            timeout_seconds=settings.timeout_seconds,
            costs=CostTracker(settings.incident_cap_usd, settings.daily_cap_usd),
        )
        state["triager"] = Triager(
            settings, client, model, load_all(settings.runbooks_dir), metrics
        )
        try:
            yield
        finally:
            if http is None:
                await client.aclose()

    app = FastAPI(title="incident-copilot triage", lifespan=lifespan)

    @app.post("/alertmanager", status_code=202)
    async def alertmanager(payload: WebhookPayload, tasks: BackgroundTasks) -> dict:
        triager = state["triager"]
        for alert in payload.alerts:
            tasks.add_task(triager.handle, payload, alert)
        return {"accepted": len(payload.alerts)}

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return render_page(list(state["triager"].recent))

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok", "runbooks": len(state["triager"].runbooks)}

    @app.get("/metrics")
    async def metrics_endpoint() -> Response:
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    return app


def __getattr__(name: str) -> FastAPI:
    # Built on first access, so importing this module (in tests) needs no environment.
    if name == "app":
        return create_app()
    raise AttributeError(name)
