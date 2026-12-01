"""Steady demo traffic for checkout-api. Standard library only.

Settings: TARGET_URL (default http://checkout-api:8000), RPS (default 10).
"""

import os
import random
import time
import urllib.error
import urllib.request
from collections import Counter

# (method, path, weight): browsing is more common than buying.
ROUTES = [("GET", "/products", 6), ("GET", "/cart", 3), ("POST", "/checkout", 1)]
REPORT_EVERY = 30.0


def pick() -> tuple[str, str]:
    method, path, _ = random.choices(ROUTES, weights=[w for *_, w in ROUTES])[0]
    return method, path


def hit(base_url: str, method: str, path: str) -> int:
    data = b"{}" if method == "POST" else None
    request = urllib.request.Request(
        base_url + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except OSError:
        return 0  # connection refused or timed out; the service may still be starting


def main() -> None:
    base_url = os.environ.get("TARGET_URL", "http://checkout-api:8000").rstrip("/")
    rps = float(os.environ.get("RPS", "10"))
    interval = 1.0 / rps
    counts: Counter[int] = Counter()
    last_report = time.monotonic()
    print(f"loadgen: {rps:g} requests a second to {base_url}", flush=True)
    while True:
        started = time.monotonic()
        counts[hit(base_url, *pick())] += 1
        if started - last_report >= REPORT_EVERY:
            summary = ", ".join(
                f"{code or 'no response'}: {n}" for code, n in sorted(counts.items())
            )
            print(f"loadgen: last {REPORT_EVERY:.0f}s {summary}", flush=True)
            counts.clear()
            last_report = started
        # Jitter keeps the traffic from looking machine-regular on the dashboards.
        time.sleep(max(0.0, interval * random.uniform(0.5, 1.5) - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
