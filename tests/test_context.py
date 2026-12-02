import asyncio

import httpx2
from conftest import FakeBackends
from triage import context


def gather(backends: FakeBackends, runbook):
    async def run():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(backends)) as client:
            return await context.gather(client, runbook, "http://prom", "http://loki", 30)

    return asyncio.run(run())


def test_runs_every_runbook_query(backends, runbooks):
    runbook = runbooks["CheckoutApiHighErrorRate"]
    evidence = gather(backends, runbook)
    assert len(evidence.results) == len(runbook.queries)
    assert evidence.metrics and evidence.logs
    assert all(not r.error for r in evidence.results)


def test_series_sorted_and_bad_values_skipped(backends, runbooks):
    evidence = gather(backends, runbooks["CheckoutApiHighErrorRate"])
    by_route = next(r for r in evidence.metrics if "by (" in r.query.text)
    assert [labels["http_route"] for labels, _ in by_route.series] == ["/checkout", "/health"]
    assert by_route.series[0][1] == 4.25


def test_log_lines_are_redacted_and_ranked(backends, runbooks):
    evidence = gather(backends, runbooks["CheckoutApiHighErrorRate"])
    lines = evidence.logs[0].lines
    joined = "\n".join(lines)
    assert "jane@example.com" not in joined
    assert "10.1.2.3" not in joined
    assert "not-a-real-value" not in joined
    top_line, count = evidence.top_log_lines(1)[0]
    assert top_line == "payment provider timeout on /checkout" and count == 2


def test_log_event_keeps_unstructured_lines():
    assert context.log_event("plain text line") == "plain text line"
    assert context.log_event('["a list"]') == '["a list"]'
    assert context.log_event('{"no": "message"}') == '{"no": "message"}'
    assert context.log_event('{"message": "boom", "path": "/x"}') == "boom on /x"


def test_backend_failures_are_recorded_not_raised(runbooks):
    backends = FakeBackends(prometheus_status=503, loki_status=500)
    evidence = gather(backends, runbooks["CheckoutApiHighLatency"])
    assert evidence.results
    assert all(r.error.startswith("HTTPStatusError") for r in evidence.results)


def test_no_runbook_means_no_queries(backends):
    assert gather(backends, None).results == []
