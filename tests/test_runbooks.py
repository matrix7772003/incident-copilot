from pathlib import Path

import pytest
import yaml
from conftest import ROOT
from triage.runbooks import RunbookError, load_all, parse

GOOD = """---
alert: DemoAlert
service: demo
slo: demo-slo
severities: [page]
---

# Demo runbook

## Symptoms
Things are bad.

## Checks

1. **Error ratio.** Look at it:

   ```promql
   sum(rate(x_total[5m]))
   ```

2. **Logs.**

   ```logql
   {service_name="demo"}
   ```

## Mitigation
Roll back.

## Escalation
Page the lead.

## Notes
Extra sections are allowed.
"""


def write(tmp_path: Path, text: str, name: str = "demo.md") -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_parses_front_matter_sections_and_queries(tmp_path):
    runbook = parse(write(tmp_path, GOOD))
    assert runbook.alert == "DemoAlert"
    assert runbook.severities == ["page"]
    assert runbook.title == "Demo runbook"
    assert runbook.check_titles == ["Error ratio.", "Logs."]
    assert [(q.language, q.check, q.text) for q in runbook.queries] == [
        ("promql", "Error ratio.", "sum(rate(x_total[5m]))"),
        ("logql", "Logs.", '{service_name="demo"}'),
    ]


def test_missing_front_matter_is_rejected(tmp_path):
    with pytest.raises(RunbookError, match="front matter"):
        parse(write(tmp_path, "# No front matter\n"))


def test_missing_key_is_rejected(tmp_path):
    with pytest.raises(RunbookError, match="'slo'"):
        parse(write(tmp_path, GOOD.replace("slo: demo-slo\n", "")))


def test_sections_out_of_order_are_rejected(tmp_path):
    text = GOOD.replace("## Mitigation", "## Later").replace("## Escalation", "## Mitigation")
    with pytest.raises(RunbookError, match="sections must be"):
        parse(write(tmp_path, text))


def test_duplicate_alert_is_rejected(tmp_path):
    write(tmp_path, GOOD, "a.md")
    write(tmp_path, GOOD, "b.md")
    with pytest.raises(RunbookError, match="already has a runbook"):
        load_all(tmp_path)


def test_repository_runbooks_parse(runbooks):
    assert set(runbooks) == {"CheckoutApiHighErrorRate", "CheckoutApiHighLatency"}
    for runbook in runbooks.values():
        assert runbook.queries, f"{runbook.path} has no queries"
        assert len(runbook.check_titles) >= 3


def test_every_slo_alert_has_a_matching_runbook(runbooks):
    """CI guard: the SLO specs and the runbooks must agree."""
    spec_files = sorted((ROOT / "slo").glob("*.yml"))
    assert spec_files, "no SLO specs found"
    alerts_in_specs = set()
    for spec_file in spec_files:
        spec = yaml.safe_load(spec_file.read_text())
        for slo in spec["slos"]:
            alerting = slo["alerting"]
            name = alerting["name"]
            alerts_in_specs.add(name)
            assert name in runbooks, f"{spec_file.name}: no runbook for {name}"
            runbook = runbooks[name]
            assert runbook.slo == slo["name"], f"{runbook.path}: slo does not match the spec"
            assert runbook.service == spec["service"], f"{runbook.path}: service mismatch"
            linked = ROOT / alerting["annotations"]["runbook"]
            assert linked.resolve() == runbook.path.resolve(), f"{name}: runbook link is wrong"
    assert alerts_in_specs == set(runbooks), "a runbook exists for an alert no SLO defines"
