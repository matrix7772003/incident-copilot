"""Metrics and logs in the shape the SLO spec and runbooks expect.

Contract (see slo/checkout-api.yml and runbooks/):
- Metric: the OpenTelemetry HTTP server duration histogram, exported to Prometheus as
  http_server_request_duration_seconds with http_route, http_request_method and
  http_response_status_code labels, and a bucket boundary at 0.3 s for the latency SLO.
- Logs: one JSON line per request with level and duration_ms, labelled
  service_name="checkout-api" in Loki.

Logs are pushed straight to Loki's push API to keep the demo small. A real deployment
would ship them through a collector (Grafana Alloy or the OpenTelemetry Collector).
"""

import json
import logging
import queue
import sys
import threading
import time
import urllib.request

from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View
from opentelemetry.sdk.resources import Resource
from prometheus_client import CollectorRegistry

SERVICE = "checkout-api"
DURATION_METRIC = "http.server.request.duration"

# OpenTelemetry's advised HTTP duration buckets, plus 0.3 s for the latency SLO threshold.
DURATION_BUCKETS = (
    0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.3, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0,
)  # fmt: skip


class Metrics:
    def __init__(self, registry: CollectorRegistry | None = None):
        self.registry = registry or CollectorRegistry()
        reader = PrometheusMetricReader(registry=self.registry)
        self.provider = MeterProvider(
            metric_readers=[reader],
            resource=Resource.create({"service.name": SERVICE}),
            views=[
                View(
                    instrument_name=DURATION_METRIC,
                    aggregation=ExplicitBucketHistogramAggregation(boundaries=DURATION_BUCKETS),
                )
            ],
        )
        meter = self.provider.get_meter("checkout-api")
        self.duration = meter.create_histogram(
            DURATION_METRIC, unit="s", description="Duration of HTTP server requests"
        )

    def record(self, seconds: float, route: str, method: str, status: int) -> None:
        self.duration.record(
            seconds,
            {
                "http.route": route,
                "http.request.method": method,
                "http.response.status_code": status,
            },
        )


def log_record(
    route: str, method: str, status: int, duration_ms: float, msg: str
) -> dict[str, object]:
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "service": SERVICE,
        "level": "error" if status >= 500 else "info",
        "msg": msg,
        "route": route,
        "method": method,
        "status": status,
        "duration_ms": round(duration_ms, 1),
    }


def push_payload(entries: list[tuple[int, str]]) -> dict:
    """Loki push API body for (unix nanoseconds, line) entries."""
    return {
        "streams": [
            {
                "stream": {"service_name": SERVICE},
                "values": [[str(ts), line] for ts, line in entries],
            }
        ]
    }


class LokiHandler(logging.Handler):
    """Batches log lines and pushes them to Loki from a background thread.

    Never blocks a request: if Loki is down or the queue is full, lines are dropped.
    """

    def __init__(self, loki_url: str, batch_size: int = 100, interval: float = 1.0):
        super().__init__()
        self.url = loki_url.rstrip("/") + "/loki/api/v1/push"
        self.batch_size = batch_size
        self.interval = interval
        self.queue: queue.Queue[tuple[int, str]] = queue.Queue(maxsize=10_000)
        self._warned = False
        threading.Thread(target=self._run, name="loki-push", daemon=True).start()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.queue.put_nowait((time.time_ns(), record.getMessage()))
        except queue.Full:
            pass

    def _run(self) -> None:
        while True:
            batch = [self.queue.get()]
            deadline = time.monotonic() + self.interval
            while len(batch) < self.batch_size and time.monotonic() < deadline:
                try:
                    batch.append(self.queue.get(timeout=max(0.0, deadline - time.monotonic())))
                except queue.Empty:
                    break
            self._send(batch)

    def _send(self, batch: list[tuple[int, str]]) -> None:
        body = json.dumps(push_payload(batch)).encode()
        request = urllib.request.Request(
            self.url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=5):
                self._warned = False
        except OSError as exc:
            if not self._warned:
                print(f"loki push failed, dropping logs: {exc}", file=sys.stderr)
                self._warned = True


def request_logger(loki_url: str = "") -> logging.Logger:
    """Logger that writes each JSON line to stdout and, if configured, to Loki."""
    logger = logging.getLogger("checkout.requests")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        stdout = logging.StreamHandler(sys.stdout)
        stdout.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(stdout)
        if loki_url:
            logger.addHandler(LokiHandler(loki_url))
    return logger
