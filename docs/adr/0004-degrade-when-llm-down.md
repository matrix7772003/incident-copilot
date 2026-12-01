# ADR-0004: Degrade to a rule-based summary when the model is unavailable

- Status: Accepted
- Date: 2026-12-01

## Context

The triage service sits on the alert path. If it depends on a model API, then an API outage, a missing key, a slow response or a spent budget could delay or drop the alert itself. An alerting pipeline that fails because an optional enrichment step failed is a reliability bug.

## Decision

The model is an enhancement, never a dependency:

1. **The alert always goes out.** The triage service posts a summary for every alert it receives, with or without the model.
2. **Fallback summary.** If there is no API key, the model call fails or times out, or the cost cap is reached, the service builds a rule-based summary from the same context: the alert, the SLO and budget burn, the top error routes and status codes, the most frequent log lines, and the runbook's checks. It is labelled "rule-based (model unavailable: <reason>)".
3. **Hard timeout.** The model call has a short timeout (default 20 seconds). On timeout, the fallback is posted; the service does not retry the model for that alert.
4. **Cost cap.** A per-incident and a daily spend cap are set by environment variables. Reaching either switches to the fallback until the cap resets.
5. **Observable.** Every model call records latency, token counts, estimated cost and outcome (ok, timeout, error, capped), so the AI path has its own metrics and can be alerted on like any dependency.

## Consequences

- Losing the model costs summary quality, not alert delivery.
- Anyone who clones the repo without an API key still sees the full flow working, with rule-based summaries.
- Two summary paths must be kept working. Unit tests cover the fallback with saved Prometheus and Loki responses, so it can't rot unnoticed.
- The timeout bounds how late a summary can be, at the cost of sometimes falling back on a slow-but-working API.

## Alternatives considered

- **Retry until the model answers.** Better summaries on a bad day, but unbounded delay on the alert path. Rejected.
- **Send the raw alert first, then the AI summary as a follow-up.** Fast and safe, but doubles the messages per alert. A reasonable option if the timeout proves too tight in practice; not the default.
