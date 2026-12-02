"""checkout-api must emit what the SLO spec and runbooks query. CI fails if that drifts."""

import json
import logging
import re

import pytest
import yaml
from checkout.chaos import Chaos, ChaosSettings
from checkout.main import create_app
from checkout.telemetry import DURATION_BUCKETS, Metrics, log_record, push_payload
from conftest import ROOT
from fastapi.testclient import TestClient


@pytest.fixture
def chaos() -> Chaos:
    return Chaos()


@pytest.fixture
def client(chaos):
    app = create_app(metrics=Metrics(), chaos=chaos, base_delay=(0, 0), loki_url="")
    with TestClient(app) as test_client:
        yield test_client


def sample(metrics_text: str, name: str, **labels: str) -> float:
    """Value of the first sample of `name` whose labels include all of `labels`."""
    for line in metrics_text.splitlines():
        if not line.startswith(name + "{"):
            continue
        found = dict(re.findall(r'(\w+)="([^"]*)"', line.split("}")[0]))
        if all(found.get(k) == v for k, v in labels.items()):
            return float(line.rsplit(" ", 1)[1])
    raise AssertionError(f"no sample {name} {labels}")


def test_metric_matches_the_slo_contract(client):
    for _ in range(3):
        assert client.get("/products").status_code == 200
    text = client.get("/metrics").text
    labels = {"http_route": "/products", "http_request_method": "GET"}
    labels["http_response_status_code"] = "200"
    assert sample(text, "http_server_request_duration_seconds_count", **labels) == 3
    assert sample(text, "http_server_request_duration_seconds_bucket", le="0.3", **labels) == 3


def test_slo_queries_use_the_exported_names():
    spec = yaml.safe_load((ROOT / "slo" / "checkout-api.yml").read_text())
    queries = " ".join(q for slo in spec["slos"] for q in slo["sli"]["events"].values())
    assert "http_server_request_duration_seconds_count" in queries
    assert 'le="0.3"' in queries
    assert 0.3 in DURATION_BUCKETS


def test_injected_errors_keep_their_route_and_spare_health(client):
    client.post("/_chaos", json={"error_share": 1.0})
    response = client.post("/checkout")
    assert response.status_code == 500
    assert response.json() == {"error": "payment provider timeout"}
    assert client.get("/health").status_code == 200
    text = client.get("/metrics").text
    assert (
        sample(
            text,
            "http_server_request_duration_seconds_count",
            http_route="/checkout",
            http_response_status_code="500",
        )
        == 1
    )
    client.delete("/_chaos")
    assert client.post("/checkout").status_code == 200


def test_injected_delay_lands_above_the_latency_threshold(client):
    client.post("/_chaos", json={"delay_ms": 320, "delay_share": 1.0})
    assert client.get("/cart").status_code == 200
    text = client.get("/metrics").text
    labels = {"http_route": "/cart", "http_response_status_code": "200"}
    assert sample(text, "http_server_request_duration_seconds_count", **labels) == 1
    assert sample(text, "http_server_request_duration_seconds_bucket", le="0.3", **labels) == 0


def test_chaos_settings_are_validated(client):
    assert client.post("/_chaos", json={"error_share": 1.5}).status_code == 422
    assert client.post("/_chaos", json={"delay_ms": -1}).status_code == 422
    assert client.get("/_chaos").json() == ChaosSettings().model_dump()


def test_scenario_files_are_valid_chaos_settings():
    for path in sorted((ROOT / "scenarios").glob("*.json")):
        ChaosSettings.model_validate(json.loads(path.read_text()))


def test_each_request_logs_one_json_line_the_runbooks_can_query(client, chaos, caplog):
    logger = logging.getLogger("checkout.requests")
    logger.addHandler(caplog.handler)
    try:
        chaos.set(ChaosSettings(error_share=1.0))
        client.post("/checkout")
    finally:
        logger.removeHandler(caplog.handler)
    record = json.loads(caplog.records[-1].getMessage())
    assert record["level"] == "error"
    assert record["msg"] == "payment provider timeout"
    assert record["route"] == "/checkout"
    assert isinstance(record["duration_ms"], float)


def test_log_record_levels():
    assert log_record("/cart", "GET", 200, 12.34, "ok")["level"] == "info"
    assert log_record("/cart", "GET", 503, 12.34, "x")["level"] == "error"


def test_loki_push_payload_labels_the_service():
    payload = push_payload([(1, '{"a": 1}')])
    assert payload == {
        "streams": [{"stream": {"service_name": "checkout-api"}, "values": [["1", '{"a": 1}']]}]
    }


def test_chaos_rolls():
    chaos = Chaos(roll=lambda: 0.4)
    chaos.set(ChaosSettings(error_share=0.5, delay_ms=600, delay_share=0.3))
    assert chaos.should_fail() is True
    assert chaos.delay_seconds() == 0.0
    chaos.reset()
    assert chaos.should_fail() is False


def test_availability_errors_read_as_zero_before_the_first_5xx():
    """Without "or vector(0)" the availability SLO has no data until something fails."""
    spec = yaml.safe_load((ROOT / "slo" / "checkout-api.yml").read_text())
    (availability,) = [s for s in spec["slos"] if s["name"] == "requests-availability"]
    error_query = " ".join(availability["sli"]["events"]["error_query"].split())
    # Bracketed, so Sloth's division can't bind to the "or".
    assert error_query.startswith("(") and error_query.endswith("or vector(0))")


def test_scrapes_and_chaos_calls_are_not_counted_as_traffic(client):
    client.get("/products")
    client.post("/_chaos", json={"error_share": 0.0})
    client.delete("/_chaos")
    client.get("/metrics")
    text = client.get("/metrics").text
    assert 'http_route="/products"' in text
    assert 'http_route="/_chaos"' not in text
    assert 'http_route="/metrics"' not in text
