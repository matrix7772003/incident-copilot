# Architecture

How a failure becomes a page and a triage summary, and which part of the repository does each step.

## Components

```mermaid
flowchart LR
  subgraph demo[Demo workload]
    loadgen[loadgen<br/>~10 req/s] --> api[checkout-api<br/>FastAPI + OpenTelemetry]
  end

  subgraph obs[Observability]
    prom[Prometheus]
    loki[Loki]
    am[Alertmanager]
    grafana[Grafana]
  end

  spec[slo/checkout-api.yml] -- Sloth, at startup --> rules[recording + burn-rate<br/>alert rules]
  rules --> prom
  api -- /metrics scrape --> prom
  api -- JSON logs --> loki
  prom -- alerts --> am
  am -- webhook --> triage[triage service]
  triage -- runbook queries --> prom
  triage -- runbook queries --> loki
  runbooks[runbooks/*.md] --> triage
  triage -. optional .-> claude[Claude API]
  triage --> out[Slack / Discord<br/>web page]
  prom --> grafana
  loki --> grafana
  triage -- /metrics --> prom
```

| Component | Where | Role |
|---|---|---|
| checkout-api | `services/checkout-api/` | Demo service. Exports the OpenTelemetry HTTP duration histogram and one JSON log line per request. `/_chaos` injects failures. |
| loadgen | `services/loadgen/` | Steady traffic, so burn rates are meaningful. |
| SLO spec | `slo/checkout-api.yml` | Two SLOs as code. Sloth turns them into Prometheus rules when the stack starts ([ADR-0001](adr/0001-slos-as-code-with-sloth.md)). |
| Prometheus | `observability/prometheus/` | Scrapes metrics, evaluates the burn-rate alerts ([ADR-0002](adr/0002-burn-rate-alerting.md)). |
| Alertmanager | `observability/alertmanager/` | Routes every alert to the triage service. While a page alert fires, the ticket alert for the same SLO is held back, so one incident gives one summary. |
| Loki | `observability/loki/` | Stores the request logs the runbooks query. |
| Grafana | `observability/grafana/` | Two dashboards as code: SLOs and the triage service. |
| triage | `services/triage/` | Gathers evidence and posts a summary. Read-only ([ADR-0003](adr/0003-ai-suggests-never-acts.md)); falls back to a rule-based summary when the model is unavailable ([ADR-0004](adr/0004-degrade-when-llm-down.md)). |

## One alert, end to end

1. `make break-it SCENARIO=errors` tells checkout-api to fail half of its requests.
2. Prometheus scrapes the error counts every 15 s. Sloth's recording rules turn them into error ratios over 5 minutes to 30 days.
3. Once the 5-minute and 1-hour error ratios are both above 14.4 times the error budget, `CheckoutApiHighErrorRate` fires with `severity="page"`.
4. Alertmanager waits 10 s to group related alerts, then calls the triage service's webhook. A ticket alert for the same SLO waits 2 minutes and is dropped if the page alert is still firing.
5. The triage service replies at once and works in the background:
   - looks up the runbook whose front matter names the alert;
   - runs the runbook's own PromQL and LogQL checks, so the runbook is also the evidence plan;
   - redacts keys, tokens, emails and IP addresses from log lines;
   - with an API key, asks Claude for a structured summary (20 s timeout, no retries, cost caps); otherwise, or on any failure, builds the rule-based summary from the same evidence.
6. The summary goes to Slack and Discord if configured, and always to the web page on port 8080, labelled as AI-drafted or rule-based.
7. The triage service's own metrics (summaries by source, model outcomes, latency, spend, tokens) appear on the triage dashboard, so the AI layer is monitored like any other dependency.

## What CI proves

| Workflow | When | Checks |
|---|---|---|
| CI | Every push and pull request | Ruff lint and format, unit tests (no network, no API key), gitleaks over the full history. |
| Stack | Every push to `main`, or by hand | Starts the whole stack on a GitHub runner, injects errors, waits for the page alert, checks there is exactly one triage summary with the right runbook link, checks the runbooks' log queries, and runs every dashboard panel query against live Prometheus. |
| Screenshots | By hand | Captures the README images and GIF from a live run. |
