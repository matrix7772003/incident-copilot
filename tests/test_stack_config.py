"""The stack's alert routing must match the labels the SLO spec puts on alerts."""

import re

import yaml
from conftest import ROOT


def load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text())


def matcher(text: str) -> tuple[str, str]:
    name, value = re.fullmatch(r'(\w+)="([^"]*)"', text).groups()
    return name, value


def test_ticket_alerts_are_held_back_while_the_page_alert_fires():
    spec = load("slo/checkout-api.yml")
    alertmanager = load("observability/alertmanager/alertmanager.yml")
    (rule,) = alertmanager["inhibit_rules"]
    source = dict(matcher(m) for m in rule["source_matchers"])
    target = dict(matcher(m) for m in rule["target_matchers"])
    for slo in spec["slos"]:
        alerting = slo["alerting"]
        assert alerting["page_alert"]["labels"].items() >= source.items()
        assert alerting["ticket_alert"]["labels"].items() >= target.items()
    assert "alertname" in rule["equal"]
    # Tickets wait long enough for a page alert that fires one evaluation later.
    (ticket_route,) = alertmanager["route"]["routes"]
    assert ticket_route["matchers"] == ['severity="ticket"']
    assert ticket_route["group_wait"] == "2m"


def test_every_alert_reaches_the_triage_service():
    alertmanager = load("observability/alertmanager/alertmanager.yml")
    receiver = alertmanager["route"]["receiver"]
    (config,) = [r for r in alertmanager["receivers"] if r["name"] == receiver]
    (webhook,) = config["webhook_configs"]
    assert webhook["url"] == "http://triage:8080/alertmanager"
    assert webhook["send_resolved"] is True
