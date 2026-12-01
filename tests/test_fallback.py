from triage import fallback
from triage.context import Evidence, QueryResult
from triage.runbooks import Query


def test_builds_summary_from_evidence(payload, runbooks):
    alert = payload.alerts[0]
    runbook = runbooks[alert.name]
    metric = Query(language="promql", check="Which routes?", text="q")
    log = Query(language="logql", check="Logs", text="l")
    evidence = Evidence(
        results=[
            QueryResult(query=metric, series=[({"http_route": "/checkout"}, 4.25)]),
            QueryResult(query=Query(language="promql", check="Broken", text="b"), error="boom"),
            QueryResult(query=log, lines=["timeout", "timeout", "other"]),
        ]
    )
    summary = fallback.build(alert, runbook, evidence, "no API key")
    assert summary.source == "rule-based"
    assert summary.headline == alert.annotations["summary"]
    assert "requests-availability" in summary.impact
    assert "Which routes?: http_route=/checkout = 4.25" in summary.evidence
    assert "Broken: query failed (boom)" in summary.evidence
    assert "log x2: timeout" in summary.evidence
    assert summary.next_checks == runbook.check_titles[:3]
    assert summary.runbook.endswith("checkout-api-availability.md")
    assert "no API key" in summary.label


def test_works_with_nothing_to_go_on(payload):
    summary = fallback.build(payload.alerts[0], None, Evidence(), "model call timed out")
    assert summary.evidence == ["No evidence gathered: no runbook queries ran for this alert."]
    assert "No runbook" in summary.next_checks[0]
    assert summary.runbook == ""
