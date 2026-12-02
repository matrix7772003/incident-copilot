"""Capture README screenshots and a GIF from a running stack.

Run from the repository root after `docker compose up -d --build`. Needs playwright and
pillow (installed by .github/workflows/screenshots.yml). Writes PNGs and demo.gif into the
output folder.

Sequence: healthy dashboard, break it, the burn-rate alert firing, the triage summary,
the dashboard while the budget burns.
"""

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

GRAFANA = "http://127.0.0.1:3000"
PROMETHEUS = "http://127.0.0.1:9090"
TRIAGE = "http://127.0.0.1:8080"
API = "http://127.0.0.1:8000"
ALERT = "CheckoutApiHighErrorRate"
VIEWPORT = {"width": 1400, "height": 900}
GIF_WIDTH = 1000


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.load(response)


def wait(what: str, check, timeout: float) -> None:
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            if check():
                print(f"ok: {what} ({time.monotonic() - start:.0f}s)", flush=True)
                return
        except OSError:
            pass
        time.sleep(5)
    sys.exit(f"timed out waiting for: {what}")


def alert_firing() -> bool:
    alerts = get_json(f"{PROMETHEUS}/api/v1/alerts")["data"]["alerts"]
    return any(a["labels"].get("alertname") == ALERT and a["state"] == "firing" for a in alerts)


def triage_posted() -> bool:
    with urllib.request.urlopen(f"{TRIAGE}/", timeout=10) as response:
        return ALERT in response.read().decode()


def dashboard_url(uid: str) -> str:
    # 8 minutes: the stack is young, so a wider range is mostly empty.
    return f"{GRAFANA}/d/{uid}/?orgId=1&kiosk&from=now-8m&to=now&refresh=off"


def caption(path: Path, text: str) -> Image.Image:
    """Frame for the GIF: the screenshot, scaled down, with a caption bar on top."""
    shot = Image.open(path).convert("RGB")
    height = round(shot.height * GIF_WIDTH / shot.width)
    shot = shot.resize((GIF_WIDTH, height), Image.LANCZOS)
    bar = 56
    frame = Image.new("RGB", (GIF_WIDTH, height + bar), (17, 18, 23))
    frame.paste(shot, (0, bar))
    draw = ImageDraw.Draw(frame)
    try:
        font = ImageFont.load_default(size=26)
    except TypeError:  # older Pillow without sized default fonts
        font = ImageFont.load_default()
    draw.text((20, 14), text, fill=(235, 235, 235), font=font)
    return frame


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("shots"))
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    wait("checkout-api healthy", lambda: get_json(f"{API}/health")["status"] == "ok", 300)
    wait("triage healthy", lambda: get_json(f"{TRIAGE}/healthz")["runbooks"] == 2, 180)
    wait("Grafana up", lambda: get_json(f"{GRAFANA}/api/health")["database"] == "ok", 180)
    print("letting healthy traffic build up for 3 minutes", flush=True)
    time.sleep(180)

    frames: list[tuple[str, str]] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT, color_scheme="dark")

        def shoot(name: str, url: str, text: str, settle: float = 8) -> None:
            # Not "networkidle": Prometheus and Grafana keep polling, so they never go idle.
            page.goto(url, wait_until="load", timeout=60_000)
            time.sleep(settle)  # let panels and tables finish drawing
            page.screenshot(path=out / f"{name}.png")
            frames.append((name, text))
            print(f"captured {name}", flush=True)

        shoot("slo-dashboard-healthy", dashboard_url("slo-overview"), "1. Healthy: budget intact")

        subprocess.run(["make", "break-it", "SCENARIO=errors"], check=True)
        wait(f"{ALERT} firing", alert_firing, 480)
        shoot(
            "alert-firing",
            f"{PROMETHEUS}/alerts?state=firing",
            "2. make break-it: burn-rate alert fires",
        )

        wait("triage summary posted", triage_posted, 180)
        shoot("triage-summary", f"{TRIAGE}/", "3. Triage summary posted for on-call", settle=2)

        time.sleep(60)  # let the burn show on the graphs
        shoot("slo-dashboard-burning", dashboard_url("slo-overview"), "4. Error budget burning")
        shoot("triage-dashboard", dashboard_url("triage"), "5. The AI layer is observable too")
        browser.close()

    subprocess.run(["make", "reset"], check=True)

    images = [caption(out / f"{name}.png", text) for name, text in frames[:4]]
    images[0].save(
        out / "demo.gif",
        save_all=True,
        append_images=images[1:],
        duration=[2500, 3000, 4500, 3000],
        loop=0,
        optimize=True,
    )
    print(f"wrote {len(frames)} screenshots and demo.gif to {out}", flush=True)


if __name__ == "__main__":
    main()
