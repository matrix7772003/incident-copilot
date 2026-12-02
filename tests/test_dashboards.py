"""Static checks on the Grafana dashboards. The stack test checks them against live data."""

import json

import pytest
import yaml
from conftest import ROOT

DASHBOARDS = sorted((ROOT / "observability/grafana/dashboards").glob("*.json"))


def datasource_uids() -> set[str]:
    path = ROOT / "observability/grafana/provisioning/datasources/datasources.yml"
    return {d["uid"] for d in yaml.safe_load(path.read_text())["datasources"]}


def test_dashboards_exist_and_uids_are_unique():
    assert len(DASHBOARDS) == 2
    uids = [json.loads(p.read_text())["uid"] for p in DASHBOARDS]
    assert len(set(uids)) == len(uids)


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda p: p.name)
def test_panels_are_well_formed(path):
    dashboard = json.loads(path.read_text())
    ids = [panel["id"] for panel in dashboard["panels"]]
    assert len(set(ids)) == len(ids), "panel ids must be unique"
    known = datasource_uids()
    for panel in dashboard["panels"]:
        grid = panel["gridPos"]
        assert grid["x"] + grid["w"] <= 24, f"{panel['title']} is wider than the grid"
        assert panel["datasource"]["uid"] in known
        assert panel["targets"], f"{panel['title']} has no query"
        for target in panel["targets"]:
            assert target["expr"].strip()
            assert "$__" not in target["expr"], "the stack test runs queries without Grafana"


def test_dashboards_are_provisioned_from_the_mounted_folder():
    provider = yaml.safe_load(
        (ROOT / "observability/grafana/provisioning/dashboards/dashboards.yml").read_text()
    )["providers"][0]
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    mounts = compose["services"]["grafana"]["volumes"]
    assert f"./observability/grafana/dashboards:{provider['options']['path']}:ro" in mounts
