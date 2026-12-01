# ADR-0001: SLOs as code, generated with Sloth

- Status: Accepted
- Date: 2026-12-01

## Context

The demo service needs SLOs that are reviewed like code, versioned with the service, and turned into Prometheus recording and alerting rules without hand-writing them. Hand-written multi-window burn-rate rules are long, repetitive and easy to get subtly wrong: one wrong window or burn factor and the alert either never fires or pages on noise.

## Decision

Each service's SLOs live in one Sloth spec (`slo/<service>.yml`, format `prometheus/v1`). The spec states the SLI as two event queries (bad events and total events), the objective, and the alert names and labels. Sloth generates the recording rules, the burn-rate alerts and the SLO metadata rules. Generated rules are build output: they are regenerated from the spec and never edited by hand.

## Consequences

- An SLO change is a one-line diff in review, and the generated rules always match the spec.
- Every SLO gets the same alerting shape (see ADR-0002), so on-call learns one pattern.
- Sloth becomes a build dependency. The spec is plain YAML with PromQL inside, so moving to another generator later means translating one file per service, not rewriting alert logic.
- SLIs must be expressible as a ratio of two counters. That fits request-based SLIs (availability, latency against a threshold), which is what this stack needs.

## Alternatives considered

- **Hand-written Prometheus rules.** Full control, but every SLO repeats about 20 lines of window and burn-factor logic. Rejected: the error-prone part is exactly the part a generator removes.
- **OpenSLO as the source format.** Vendor-neutral, but Sloth's own format is the one that carries the page and ticket alert settings this stack relies on. Revisit if a second generator or vendor tool needs to read the same specs.
- **Pyrra.** Similar generator with a good UI, but it runs as a Kubernetes operator or extra service. Sloth runs as a single CLI step, which suits a docker compose stack.
