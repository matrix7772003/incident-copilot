# Error-budget policy

This policy says what the team does as an SLO's error budget gets spent. It exists so that the trade-off between shipping features and fixing reliability is agreed in advance, not argued during an incident.

## Scope

Applies to every SLO defined in `slo/`. Today that is `checkout-api`:

| SLO | Objective (30-day rolling window) | Error budget |
|---|---|---|
| Availability: requests not returning 5xx | 99.9% | 0.1% of requests (about 43 minutes of full outage) |
| Latency: requests served under 300 ms | 99% | 1% of requests may be slower |

## Roles

- **Service owner**: the engineering team that ships the service. Owns the SLO and acts on this policy.
- **SRE lead**: owns the policy, runs the monthly review, and can approve exceptions.
- **Engineering manager**: signs off on a release during a freeze.

## Thresholds

Budget spent is measured over the rolling 30-day window, as shown on the error-budget dashboard.

| Budget spent | What happens |
|---|---|
| Under 50% | Normal work. Ship as usual. |
| 50% | The service owner reviews what spent the budget at the next weekly ops review and names the top cause. |
| 75% | Reliability work takes priority for the owning team. Each release needs a rollback plan and a second reviewer. Planned risky changes (migrations, dependency upgrades) wait unless they reduce risk. |
| 100% | **Feature freeze** for the service. Only reliability, security and legal fixes ship until the budget is back under 100% on the rolling window. Any other release needs written sign-off from the engineering manager and the SRE lead. |

## Single-incident rule

Any one incident that spends more than 20% of a monthly budget gets a blameless postmortem (`docs/postmortem-template.md`) within five working days, whatever the running total.

## What counts against the budget

- Everything users experienced counts, including failures caused by dependencies and planned maintenance. Users don't care whose fault it was.
- If a dependency keeps spending the budget, the answer is to design around it (timeouts, fallbacks, caching) or to renegotiate the SLO, not to exclude it from the count.
- Bad data in the SLI itself (a broken exporter, a scrape gap) is fixed and noted in the monthly review. The budget is not adjusted after the fact.

## When the SLO is wrong

If the team keeps hitting the freeze while users aren't complaining, the target may be too strict. If users complain while the budget looks healthy, the SLI may be measuring the wrong thing. Either way, change the SLO through a pull request to `slo/` with the evidence, approved by the service owner and the SRE lead. Never mute an alert instead.

## Review

- **Monthly**: budget spent per SLO, top causes, actions from postmortems.
- **Quarterly**: whether each SLO's target and SLI still match what users experience.
