# incident-copilot

An SRE reference stack where SLO burn-rate alerts arrive with an AI-drafted triage summary, and a human stays in charge.

> Not affiliated with GitHub Copilot or Microsoft. "Copilot" here means an assistant for the on-call engineer.

![Healthy, then broken: the burn-rate alert fires and a triage summary is posted](docs/img/demo.gif)

[![CI](https://github.com/matrix7772003/incident-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/matrix7772003/incident-copilot/actions/workflows/ci.yml)
[![Stack](https://github.com/matrix7772003/incident-copilot/actions/workflows/stack.yml/badge.svg)](https://github.com/matrix7772003/incident-copilot/actions/workflows/stack.yml)

## What it shows

- **SLOs as code.** Two SLOs for a demo service, written as a Sloth spec and turned into Prometheus rules when the stack starts.
- **Burn-rate alerting.** Multi-window, multi-burn-rate alerts: page on a fast burn, ticket on a slow one. One incident gives one summary.
- **AI triage that suggests and never acts.** Each alert goes to a triage service that runs the matching runbook's queries, redacts the results and posts a summary for the on-call engineer. It holds no credentials that could change anything.
- **Graceful degradation.** No API key, a timeout, an error or a spent budget: the alert still goes out, with a rule-based summary built from the same evidence.
- **The operating model.** Decision records, an error-budget policy, an on-call guide, runbooks and a postmortem template: the documents a reliability team actually runs on.

## Quick start

Works without an API key. Needs Docker with Compose 2.24 or later, or a GitHub Codespace (**Code**, then **Codespaces**, then **Create codespace on main**; 2-core is enough).

```bash
make up                         # build and start everything (first run takes a few minutes)
make break-it SCENARIO=errors   # half of all requests start failing
make reset                      # back to healthy
```

Within about a minute of `make break-it`, `CheckoutApiHighErrorRate` fires and the triage page shows a summary. `make down` stops the stack and deletes its data.

| Port | What |
|---|---|
| 3000 | Grafana: "checkout-api SLOs" and "Triage service" dashboards (anonymous, read-only) |
| 9090 | Prometheus, including the Alerts page |
| 9093 | Alertmanager |
| 8080 | Triage service: latest summaries |
| 8000 | checkout-api |
| 3100 | Loki (logs API; browse logs in Grafana Explore) |

For AI-drafted summaries, copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. Spending is capped at $0.50 per incident and $5 a day by default. Slack and Discord webhooks are optional.

## How it works

![Prometheus alert firing](docs/img/alert-firing.png)

1. **SLOs.** `slo/checkout-api.yml` defines availability (99.9% of requests not 5xx) and latency (99% of requests under 300 ms) over 30 days.
2. **Alerts.** Sloth generates the Google SRE Workbook burn-rate alerts: page at 14.4x over 1 hour and 6x over 6 hours, ticket at 3x over 1 day and 1x over 3 days. Both windows of a pair must agree, so blips don't page and alerts clear soon after recovery.
3. **Triage.** Alertmanager calls the triage service. It finds the runbook whose front matter names the alert, runs that runbook's own PromQL and LogQL checks, and redacts keys, tokens, emails and IP addresses from the log lines.
4. **Summary.** With a key, Claude drafts a structured summary: what is broken, impact against the SLO, likely cause with its evidence, and the next three checks. Without one, or if the call fails, the rule-based summary lists the same evidence. Either way it is labelled with how it was made.

![Triage summary](docs/img/triage-summary.png)

The triage service exports its own metrics, so the AI layer is watched like any other dependency:

![Triage dashboard](docs/img/triage-dashboard.png)

More detail, including a diagram and the path of one alert from start to finish: [docs/architecture.md](docs/architecture.md).

## Design decisions

| Decision | In one line |
|---|---|
| [ADR-0001: SLOs as code, generated with Sloth](docs/adr/0001-slos-as-code-with-sloth.md) | A one-line SLO change in review, and rules that always match the spec. |
| [ADR-0002: Alert on burn rate, not thresholds](docs/adr/0002-burn-rate-alerting.md) | A page always means real error budget is burning; slow leaks become tickets. |
| [ADR-0003: The AI suggests; it never acts](docs/adr/0003-ai-suggests-never-acts.md) | The worst a bad or manipulated summary can do is mislead a human who can check its evidence. |
| [ADR-0004: Degrade when the model is down](docs/adr/0004-degrade-when-llm-down.md) | Losing the model costs summary quality, never alert delivery. |

Operating documents: [error-budget policy](docs/error-budget-policy.md), [on-call](docs/on-call.md), [postmortem template](docs/postmortem-template.md), [runbook format](runbooks/README.md).

## Safety

- **Read-only.** The triage service can query Prometheus and Loki and post to chat. Nothing else.
- **Logs are untrusted input.** They go to the model inside marked data sections, with any text that could close a section removed, and the instructions say to treat them as evidence only. The service has no actions it could be talked into anyway.
- **Redaction before anything leaves.** Keys, tokens, JWTs, emails and IP addresses are stripped at fetch time.
- **Bounded cost and time.** A 20 s timeout, no retries, and a per-incident and a daily cap, checked against a worst-case estimate before each call.
- **Chat-safe output.** Slack text is escaped and Discord mentions are disabled, so alert text can't ping a channel.

## Failure scenarios

| Scenario | What it does | Alert |
|---|---|---|
| `errors` | 50% of checkout-api requests return 500 | `CheckoutApiHighErrorRate` pages within about a minute (measured in CI) |
| `latency` | 600 ms added to every request | `CheckoutApiHighLatency` pages once the slow share outweighs the healthy history: within minutes on a fresh stack, about 9 minutes after an hour of healthy traffic |

Scenarios are JSON files in [`scenarios/`](scenarios); add one and `make break-it SCENARIO=<name>` picks it up.

## Testing

- **CI** on every push: lint, unit tests (no network, no API key) and a gitleaks scan of the full history.
- **Stack** on every push to `main`: the whole stack on a GitHub runner, broken on purpose and checked end to end. The alert fires, exactly one summary is posted with the right runbook, the runbooks' log queries return lines, and every dashboard panel has data.

## Deliberate simplifications

- checkout-api pushes logs straight to Loki's API. A real deployment would ship them through a collector such as Grafana Alloy or the OpenTelemetry Collector.
- Loki and Prometheus run as single processes with local disk and short retention.
- Traffic is synthetic and steady, which keeps burn rates readable.

## Roadmap

- [x] Repository scaffold
- [x] Operating docs (ADRs, error-budget policy, on-call model, runbooks), SLO specs, triage service
- [x] Full stack, live alerts and triage, dashboards, end-to-end CI
- [ ] Postmortem drafts from the incident timeline
- [ ] More scenarios: a bad deploy, a memory leak
- [ ] Kubernetes option (kind and Helm)
- [ ] An evaluation set that scores triage summaries against known causes

## Development

```bash
make install   # dev tools and service dependencies
make lint
make test
```

## About

Built by Anderson So. More at [andersonso.com](https://andersonso.com).

## License

Copyright 2026 Anderson So. Licensed under the Apache License 2.0; see [LICENSE](LICENSE).
