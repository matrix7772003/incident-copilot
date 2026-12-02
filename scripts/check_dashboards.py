"""Check the Grafana dashboards against a running stack. Standard library only.

1. Grafana has loaded every dashboard in observability/grafana/dashboards/.
2. Every panel query runs in Prometheus without an error and returns data.

A panel that silently shows "No data" (a renamed metric, a typo in a label) fails here.
Run from the repository root while the stack is up, after traffic and an alert exist.
"""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

GRAFANA = "http://127.0.0.1:3000"
PROMETHEUS = "http://127.0.0.1:9090"
DASHBOARDS = Path("observability/grafana/dashboards")


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.load(response)


def main() -> int:
    failures = []
    for path in sorted(DASHBOARDS.glob("*.json")):
        dashboard = json.loads(path.read_text())
        uid = dashboard["uid"]
        try:
            loaded = get(f"{GRAFANA}/api/dashboards/uid/{uid}")["dashboard"]
        except OSError as exc:
            failures.append(f"{path.name}: Grafana has not loaded uid {uid!r} ({exc})")
            continue
        if len(loaded["panels"]) != len(dashboard["panels"]):
            failures.append(f"{path.name}: Grafana shows a different panel count")
        for panel in dashboard["panels"]:
            for target in panel.get("targets", []):
                expr = target["expr"]
                query = urllib.parse.urlencode({"query": expr})
                try:
                    body = get(f"{PROMETHEUS}/api/v1/query?{query}")
                except OSError as exc:
                    failures.append(f"{uid} / {panel['title']}: query failed ({exc})")
                    continue
                result = body.get("data", {}).get("result", [])
                if body.get("status") != "success":
                    failures.append(f"{uid} / {panel['title']}: {body.get('error')}")
                elif not result:
                    failures.append(f"{uid} / {panel['title']}: no data for {expr}")
                else:
                    print(f"ok: {uid} / {panel['title']} ({len(result)} series)")
    for failure in failures:
        print(f"FAIL: {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
