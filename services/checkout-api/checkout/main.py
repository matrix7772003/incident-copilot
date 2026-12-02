"""checkout-api HTTP service.

Run with: uvicorn checkout.main:app --host 0.0.0.0 --port 8000
"""

import asyncio
import json
import os
import random
import time

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.routing import Match

from .chaos import Chaos, ChaosSettings
from .telemetry import Metrics, log_record, request_logger

# Routes that failure injection never touches, so the stack can always be observed and reset.
UNAFFECTED = ("/health", "/metrics", "/_chaos")

PRODUCTS = [
    {"id": "p-100", "name": "Espresso beans", "price": 18.50},
    {"id": "p-200", "name": "Pour-over kettle", "price": 64.00},
    {"id": "p-300", "name": "Ceramic mug", "price": 12.00},
]


def create_app(
    metrics: Metrics | None = None,
    chaos: Chaos | None = None,
    base_delay: tuple[float, float] = (0.005, 0.06),
    loki_url: str | None = None,
) -> FastAPI:
    metrics = metrics or Metrics()
    chaos = chaos or Chaos()
    logger = request_logger(os.environ.get("LOKI_URL", "") if loki_url is None else loki_url)
    app = FastAPI(title="checkout-api")

    def route_template(request: Request) -> str:
        # Resolved before the handler runs, so injected failures still carry their route.
        for route in app.router.routes:
            match, _ = route.matches(request.scope)
            if match == Match.FULL:
                return getattr(route, "path", "unmatched")
        return "unmatched"

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        route_path = route_template(request)
        affected = route_path != "unmatched" and not route_path.startswith(UNAFFECTED)
        msg = "request completed"

        if affected:
            delay = chaos.delay_seconds()
            if delay:
                msg = "slow response from payment provider"
                await asyncio.sleep(delay)
        if affected and chaos.should_fail():
            response: Response = JSONResponse({"error": "payment provider timeout"}, 500)
            msg = "payment provider timeout"
        else:
            response = await call_next(request)

        # The scrape and the failure switch are not customer traffic: keep them out of the SLIs.
        if route_path not in ("/metrics", "/_chaos"):
            elapsed = time.perf_counter() - started
            metrics.record(elapsed, route_path, request.method, response.status_code)
            if response.status_code >= 500 and msg == "request completed":
                msg = "internal error"
            record = log_record(
                route_path, request.method, response.status_code, elapsed * 1000, msg
            )
            logger.info(json.dumps(record))
        return response

    async def work() -> None:
        low, high = base_delay
        if high > 0:
            await asyncio.sleep(random.uniform(low, high))

    @app.get("/products")
    async def products() -> list[dict]:
        await work()
        return PRODUCTS

    @app.get("/cart")
    async def cart() -> dict:
        await work()
        return {"items": [{"product": "p-100", "quantity": 2}], "total": 37.00}

    @app.post("/checkout")
    async def checkout() -> dict:
        await work()
        return {"order_id": f"o-{random.randint(10_000, 99_999)}", "status": "confirmed"}

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics_endpoint() -> Response:
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    @app.get("/_chaos")
    async def get_chaos() -> ChaosSettings:
        return chaos.settings

    @app.post("/_chaos")
    async def set_chaos(settings: ChaosSettings) -> ChaosSettings:
        chaos.set(settings)
        return chaos.settings

    @app.delete("/_chaos")
    async def reset_chaos() -> ChaosSettings:
        chaos.reset()
        return chaos.settings

    return app


def __getattr__(name: str) -> FastAPI:
    # Built on first access, so importing this module (in tests) starts no log shipping.
    if name == "app":
        return create_app()
    raise AttributeError(name)
