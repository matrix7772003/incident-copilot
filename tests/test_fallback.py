from triage import fallback
from triage.context import Evidence, QueryResult
from triage.runbooks import Query, load_all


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
    assert "Which routes? http_route=/checkout = 4.25" in summary.evidence
    assert "Broken: query failed (boom)" in summary.evidence
    assert "log x2: timeout" in summary.evidence
    assert summary.next_checks == runbook.check_titles[:3]
    assert summary.runbook == "runbooks/checkout-api-availability.md"


def test_runbook_link_is_the_repository_path_wherever_it_is_mounted(payload, runbooks, tmp_path):
    source = runbooks["CheckoutApiHighErrorRate"].path
    mounted = tmp_path / "srv" / "runbooks"
    mounted.mkdir(parents=True)
    (mounted / source.name).write_text(source.read_text())
    runbook = load_all(mounted)["CheckoutApiHighErrorRate"]
    summary = fallback.build(payload.alerts[0], runbook, Evidence(), "no API key")
    assert summary.runbook == "runbooks/checkout-api-availability.md"


def test_repeated_json_log_lines_are_counted_once(payload):
    log = Query(language="logql", check="Logs", text="l")
    lines = [
        f'{{"ts": "2026-12-02T04:47:2{i}Z", "level": "error", "msg": "payment provider timeout",'
        f' "route": "/products", "status": 500, "duration_ms": 0.{i}}}'
        for i in range(5)
    ]
    evidence = Evidence(results=[QueryResult(query=log, lines=lines)])
    summary = fallback.build(payload.alerts[0], None, evidence, "no API key")
    log_items = [item for item in summary.evidence if item.startswith("log ")]
    assert log_items == ["log x5: payment provider timeout on /products (status 500)"]
    assert "no API key" in summary.label


def test_works_with_nothing_to_go_on(payload):
    summary = fallback.build(payload.alerts[0], None, Evidence(), "model call timed out")
    assert summary.evidence == ["No evidence gathered: no runbook queries ran for this alert."]
    assert "No runbook" in summary.next_checks[0]
    assert summary.runbook == ""


def test_unlabelled_results_show_just_the_value(payload):
    metric = Query(language="promql", check="How bad, and is it still happening?", text="q")
    labelled = Query(language="promql", check="Which routes", text="r")
    evidence = Evidence(
        results=[
            QueryResult(query=metric, series=[({}, 0.09995)]),
            QueryResult(query=labelled, series=[({"http_route": "/cart"}, 0.2)]),
        ]
    )
    summary = fallback.build(payload.alerts[0], None, evidence, "no API key")
    assert summary.evidence[0] == "How bad, and is it still happening? 0.09995"
    assert summary.evidence[1] == "Which routes: http_route=/cart = 0.2"
