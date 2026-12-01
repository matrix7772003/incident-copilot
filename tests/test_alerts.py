from triage.alerts import Alert, WebhookPayload, incident_key


def test_parses_alertmanager_payload(payload):
    assert payload.status == "firing"
    assert len(payload.alerts) == 1
    alert = payload.alerts[0]
    assert alert.name == "CheckoutApiHighErrorRate"
    assert alert.severity == "page"
    assert alert.firing
    assert alert.startsAt is not None and alert.startsAt.year == 2026


def test_severity_falls_back_to_sloth_label():
    alert = Alert(status="firing", labels={"alertname": "X", "sloth_severity": "ticket"})
    assert alert.severity == "ticket"
    assert Alert(status="firing").severity == "unknown"
    assert Alert(status="resolved").name == "unknown"


def test_incident_key_prefers_group_key(payload):
    alert = payload.alerts[0]
    assert incident_key(payload, alert) == payload.groupKey
    assert incident_key(WebhookPayload(), alert) == alert.fingerprint


def test_ignores_unknown_fields():
    payload = WebhookPayload.model_validate({"alerts": [], "truncatedAlerts": 3, "extra": "x"})
    assert payload.alerts == []
