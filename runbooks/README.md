# Runbooks

One runbook per alert. Each file follows the format below so that people can scan it under pressure and the triage service can parse it.

## Format

Every runbook starts with YAML front matter, then four required sections in this order.

````markdown
---
alert: CheckoutApiHighErrorRate   # exact alert name from the SLO spec
service: checkout-api
slo: requests-availability         # SLO name from slo/<service>.yml
severities: [page, ticket]         # which alert severities this runbook covers
---

# <Human title>

## Symptoms
What the alert means and what users experience.

## Checks
Numbered checks, most likely cause first. Each check says what to look at
and what a bad result looks like. PromQL goes in ```promql blocks.

## Mitigation
Actions that stop user impact, safest first.

## Escalation
When and to whom to escalate.
````

## Rules

- The `alert` value must match the `alerting.name` in the SLO spec exactly. The triage service looks runbooks up by alert name.
- The four section headings (`Symptoms`, `Checks`, `Mitigation`, `Escalation`) must be present and spelled exactly like this. Extra sections are allowed after them.
- Checks are written as things to look at, not commands to run blindly. Mitigation steps say what to verify after each action.
- Queries use the same metric names and labels as the SLO spec, so a responder can paste them straight into Prometheus.
- Keep a runbook to one screen where possible. Link out for background.

## Index

| Alert | Runbook |
|---|---|
| CheckoutApiHighErrorRate | [checkout-api-availability.md](checkout-api-availability.md) |
| CheckoutApiHighLatency | [checkout-api-latency.md](checkout-api-latency.md) |
