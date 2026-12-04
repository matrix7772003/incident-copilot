---
alert: CheckoutApiHighErrorRate
service: checkout-api
slo: requests-availability
severities: [page, ticket]
---

# checkout-api: availability budget burning

## Symptoms

More than the allowed 0.1% of `checkout-api` requests are returning 5xx. Users see failed checkouts or error pages.

- **Page**: the budget is burning fast (2% of the monthly budget in an hour, or 5% in six hours). Act now.
- **Ticket**: a slow leak (10% of the budget in a day or three days). Fix it before the budget hits 75%; see `docs/error-budget-policy.md`.

## Checks

1. **How bad, and is it still happening?** Current error ratio over the last 5 minutes:

   ```promql
   sum(rate(http_server_request_duration_seconds_count{job="checkout-api",http_response_status_code=~"5.."}[5m]))
   /
   sum(rate(http_server_request_duration_seconds_count{job="checkout-api"}[5m]))
   ```

   Above 0.001 means the SLO is being missed right now.

2. **Did something just change?** A deploy or config change in the 30 minutes before the burn started is the most likely cause. Check the deploy and config history for checkout-api. (This demo has no deploy pipeline, so here the only change is a `make break-it` scenario.)

3. **Which routes and status codes?** One route failing points at a code path; all routes failing points at a dependency or the platform.

   ```promql
   sum by (http_route, http_response_status_code) (
     rate(http_server_request_duration_seconds_count{job="checkout-api",http_response_status_code=~"5.."}[5m])
   )
   ```

4. **What do the logs say?** In Loki, look at errors for the service and group the messages:

   ```logql
   {service_name="checkout-api"} | json | level="error"
   ```

   Look for one repeated message (a dependency timing out, a bad config value) rather than many different ones.

5. **Is the service starved?** Check restarts, CPU and memory for the service's containers. A crash loop or out-of-memory kills show up as 5xx from whatever sits in front of it.

## Mitigation

1. **Recent change?** Roll it back. Verify the error ratio from check 1 drops within 5 to 10 minutes.
2. **One dependency failing?** Fail over or disable the feature that calls it, if a switch exists. Verify the affected route recovers.
3. **Overloaded?** Scale out or shed non-critical traffic. Verify errors fall and latency holds.
4. **Nothing obvious?** Restart one instance at a time and watch whether it recovers. Treat this as buying time, not a fix.

After mitigation, the page alert clears once the short window recovers. Keep the incident open until the error ratio has stayed under 0.001 for 30 minutes.

## Escalation

- Not mitigated within 30 minutes, or more than half of requests failing: declare SEV1 and page the SRE lead (`docs/on-call.md`).
- Cause is in a dependency owned by another team: page their on-call and keep the incident open on our side.
- Any incident spending more than 20% of the monthly budget needs a postmortem (`docs/postmortem-template.md`).

## In this demo

`make break-it SCENARIO=errors` makes `checkout-api` return 5xx for a share of requests. Check 3 shows the affected route, and mitigation is `make reset`.
