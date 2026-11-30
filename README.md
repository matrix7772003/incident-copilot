# incident-copilot

An SRE reference stack where SLO burn-rate alerts arrive with an AI-drafted triage summary, and a human stays in charge.

> Not affiliated with GitHub Copilot or Microsoft. "Copilot" here means an assistant for the on-call engineer.

## Status

Work in progress. The stack, SLOs and triage layer land over the next milestones (see the roadmap below).

## What it will do

- Run a small demo service with full observability (Prometheus, Grafana, Alertmanager, Loki) from one command.
- Define SLOs as code and alert on error-budget burn rate, not raw thresholds.
- Break things on purpose with `make break-it` and watch the alerts fire.
- Send each alert to a triage service that gathers metrics, logs and the matching runbook, then posts an AI-drafted summary for the on-call engineer. The AI suggests; it never acts.
- Keep working without an API key: a rule-based summary takes over when the model is unavailable.

## Roadmap

- [x] Repository scaffold
- [ ] Operating docs (ADRs, error-budget policy, on-call model, runbooks), SLO specs, triage service
- [ ] Full stack, live alerts and triage, GitHub Codespaces support
- [ ] Postmortem drafts, more failure scenarios, Kubernetes option

## Development

```sh
make install   # dev tools (ruff, pytest)
make lint
make test
```

## License

Copyright 2026 Anderson So. Licensed under the Apache License 2.0; see [LICENSE](LICENSE).
