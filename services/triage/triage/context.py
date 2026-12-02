"""Gather evidence for an alert: run the runbook's PromQL and LogQL checks (read-only).

Query failures are recorded as evidence, never raised: a missing metric or an
unreachable Loki must not stop the summary from going out.
"""

import json
import time
from collections import Counter
from dataclasses import dataclass, field

import httpx2

from .redact import redact
from .runbooks import Query, Runbook

MAX_SERIES = 10
MAX_LOG_LINES = 50


@dataclass
class QueryResult:
    query: Query
    series: list[tuple[dict[str, str], float]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    error: str = ""


@dataclass
class Evidence:
    results: list[QueryResult] = field(default_factory=list)

    @property
    def metrics(self) -> list[QueryResult]:
        return [r for r in self.results if r.query.language == "promql"]

    @property
    def logs(self) -> list[QueryResult]:
        return [r for r in self.results if r.query.language == "logql"]

    def top_log_lines(self, n: int = 5) -> list[tuple[str, int]]:
        """Most frequent log events, grouped by message so timestamps don't split them."""
        counts = Counter(log_event(line) for r in self.logs for line in r.lines)
        return counts.most_common(n)


def log_event(line: str) -> str:
    """What a log line says, without the parts that differ on every repeat.

    For a JSON line with a message: "<message> on <route> (status <status>)", with the
    route and status only when present. Any other line is returned as it is.
    """
    try:
        record = json.loads(line)
    except ValueError:
        return line
    if not isinstance(record, dict):
        return line
    message = record.get("msg") or record.get("message")
    if not message:
        return line
    text = str(message)
    route = record.get("route") or record.get("path")
    if route:
        text += f" on {route}"
    status = record.get("status")
    if status is not None:
        text += f" (status {status})"
    return text


async def prometheus_query(client: httpx2.AsyncClient, base_url: str, query: Query) -> QueryResult:
    result = QueryResult(query=query)
    try:
        response = await client.get(f"{base_url}/api/v1/query", params={"query": query.text})
        response.raise_for_status()
        body = response.json()
        if body.get("status") != "success":
            result.error = str(body.get("error", "query failed"))
            return result
        series = []
        for item in body["data"]["result"]:
            try:
                value = float(item["value"][1])
            except (KeyError, IndexError, TypeError, ValueError):
                continue
            series.append((dict(item.get("metric", {})), value))
        series.sort(key=lambda s: s[1], reverse=True)
        result.series = series[:MAX_SERIES]
    except (httpx2.HTTPError, ValueError, KeyError) as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    return result


async def loki_query(
    client: httpx2.AsyncClient, base_url: str, query: Query, lookback_minutes: int
) -> QueryResult:
    result = QueryResult(query=query)
    end_ns = time.time_ns()
    start_ns = end_ns - lookback_minutes * 60 * 1_000_000_000
    params = {
        "query": query.text,
        "start": str(start_ns),
        "end": str(end_ns),
        "limit": str(MAX_LOG_LINES),
        "direction": "backward",
    }
    try:
        response = await client.get(f"{base_url}/loki/api/v1/query_range", params=params)
        response.raise_for_status()
        body = response.json()
        if body.get("status") != "success":
            result.error = str(body.get("error", "query failed"))
            return result
        entries = []
        for stream in body["data"]["result"]:
            for ts, line in stream.get("values", []):
                entries.append((int(ts), line))
        entries.sort(reverse=True)
        # Redact here, so raw log text never reaches the prompt, the fallback or a webhook.
        result.lines = [redact(line.strip()) for _, line in entries[:MAX_LOG_LINES]]
    except (httpx2.HTTPError, ValueError, KeyError, TypeError) as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    return result


async def gather(
    client: httpx2.AsyncClient,
    runbook: Runbook | None,
    prometheus_url: str,
    loki_url: str,
    lookback_minutes: int,
) -> Evidence:
    evidence = Evidence()
    if runbook is None:
        return evidence
    for query in runbook.queries:
        if query.language == "promql":
            evidence.results.append(await prometheus_query(client, prometheus_url, query))
        else:
            evidence.results.append(await loki_query(client, loki_url, query, lookback_minutes))
    return evidence
