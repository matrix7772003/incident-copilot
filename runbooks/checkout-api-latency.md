---
alert: CheckoutApiHighLatency
service: checkout-api
slo: requests-latency
severities: [page, ticket]
---

# checkout-api: latency budget burning

## Symptoms

More than the allowed 1% of `checkout-api` requests are taking longer than 300 ms. Users see slow checkouts, spinners and timeouts, and may retry, which adds load.

- **Page**: the budget is burning fast (2% of the monthly budget in an hour, or 5% in six hours). Act now.
- **Ticket**: a slow leak (10% of the budget in a day or three days). Fix it before the budget hits 75%; see `docs/error-budget-policy.md`.

## Checks

1. **How bad, and is it still happening?** Share of requests slower than 300 ms over the last 5 minutes:

   ```promql
   1 - (
     sum(rate(http_server_request_duration_seconds_bucket{job="checkout-api",le="0.3"}[5m]))
     /
     sum(rate(http_server_request_duration_seconds_count{job="checkout-api"}[5m]))
   )
   ```

   Above 0.01 means the SLO is being missed right now.

2. **Did something just change?** A deploy or config change in the 30 minutes before the burn started is the most likely cause. Check the deploy and config history for checkout-api. (This demo has no deploy pipeline, so here the only change is a `make break-it` scenario.)

3. **Which routes are slow?** p95 per route:

   ```promql
   histogram_quantile(0.95,
     sum by (http_route, le) (
       rate(http_server_request_duration_seconds_bucket{job="checkout-api"}[5m])
     )
   )
   ```

   One slow route points at a code path or the dependency it calls. Every route slow points at saturation or a shared dependency.

4. **Is it load?** Compare request rate now with the same time yesterday. A traffic spike with flat capacity explains a latency burn on its own.

   ```promql
   sum(rate(http_server_request_duration_seconds_count{job="checkout-api"}[5m]))
   ```

5. **Is it a dependency?** In Loki, look for slow or timed-out calls:

   ```logql
   {service_name="checkout-api"} | json | duration_ms > 300
   ```

   If traces are available, open a slow trace and see which span takes the time.

6. **Is the service starved?** Check CPU throttling, memory pressure and garbage collection pauses for the service's containers.

## Mitigation

1. **Recent change?** Roll it back. Verify the slow share from check 1 drops within 5 to 10 minutes.
2. **Traffic spike?** Scale out. If scaling isn't possible, shed or rate-limit non-critical traffic.
3. **Slow dependency?** Tighten its timeout, serve from cache, or disable the feature that calls it, if a switch exists. Watch the error SLO while doing this: shorter timeouts turn slowness into errors.
4. **Nothing obvious?** Restart one instance at a time and watch whether it recovers. Treat this as buying time, not a fix.

After mitigation, the page alert clears once the short window recovers. Keep the incident open until the slow share has stayed under 0.01 for 30 minutes.

## Escalation

- Not mitigated within 30 minutes, or most requests timing out: declare SEV1 and page the SRE lead (`docs/on-call.md`).
- Cause is in a dependency owned by another team: page their on-call and keep the incident open on our side.
- Any incident spending more than 20% of the monthly budget needs a postmortem (`docs/postmortem-template.md`).

## In this demo

`make break-it SCENARIO=latency` adds a delay to every `checkout-api` request. Check 3 shows the affected route, and mitigation is `make reset`.
