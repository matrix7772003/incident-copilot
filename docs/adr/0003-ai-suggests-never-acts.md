# ADR-0003: The AI suggests; it never acts

- Status: Accepted
- Date: 2026-12-01

## Context

The triage service sends alert context (metrics, log lines, the matching runbook) to a language model and posts its summary for the on-call engineer. A model can be wrong with confidence, and the log lines it reads are written by the system under investigation, which means anything that reaches a log (a request header, a user-supplied field) can try to steer it.

## Decision

The triage service is read-only and advisory:

1. **No actions.** It has read access to Prometheus and Loki and write access only to the chat webhook and its own page. It holds no credentials that could restart, scale, roll back or change anything. Remediation stays with a human, using the runbook.
2. **Logs and alert text are untrusted data.** They are passed to the model inside clearly marked data sections, and the instructions tell the model to treat them as evidence only. Nothing in them can change what the service does, because the service has nothing it can be talked into doing.
3. **Redact before sending.** Tokens, keys, email addresses and IP addresses are stripped from log lines before they leave the service.
4. **Show the evidence.** Every summary lists the queries and log lines it used, so the engineer can check the reasoning instead of trusting it.
5. **Label it.** Every summary is marked as AI-drafted, with the model name.

## Consequences

- The worst case of a bad or manipulated summary is a misleading suggestion that a human reads, checks against the listed evidence and ignores. It can't become an outage.
- Prompt injection through logs is contained by the lack of capability, not only by prompt wording.
- Time to mitigate still depends on the human acting. The gain is in time to understand: the engineer starts from a summary, the evidence and the runbook instead of a bare alert.
- Any future "let it act" feature needs its own ADR, with per-action human approval and an audit trail.

## Alternatives considered

- **Automated remediation for known causes** (for example, roll back the last deploy when the error rate spikes right after it). Valuable in mature setups, but it belongs in deterministic, tested automation, not in a model's judgement. Out of scope.
- **Human approval buttons on model-proposed actions.** A reasonable next step, but it adds credentials and an action path to the service. Deferred until the read-only version has a track record.
