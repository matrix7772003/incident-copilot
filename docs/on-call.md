# On-call

How alerts reach a person, how fast they respond, and how incidents are run and handed over.

## Severities

| Severity | What it means | Source | Response |
|---|---|---|---|
| SEV1 | Most users affected, or data at risk | Page alert, or declared by a human | Acknowledge within 5 minutes. Incident commander assigned. Status updates every 30 minutes. |
| SEV2 | A key flow degraded for a noticeable share of users | Page alert (fast budget burn) | Acknowledge within 5 minutes. Mitigate first, investigate after. |
| SEV3 | Budget burning slowly; no urgent user impact | Ticket alert (slow budget burn) | Pick up the next working day. Fix before the 75% budget threshold. |
| SEV4 | Cosmetic or internal issue | Human-raised ticket | Normal backlog. |

Page alerts come from the fast-burn pair in ADR-0002 and open as SEV2. The responder raises the severity to SEV1 if the impact turns out to be wider. Ticket alerts open as SEV3.

## Paging vs ticket

Only alerts that need a human in the next few minutes page. Everything else is a ticket. If a page turns out not to need immediate action, that is a bug in the alert: raise a ticket to fix the SLO or the alert, don't just acknowledge and move on.

## Escalation

1. **Primary on-call** gets the page.
2. Not acknowledged within 15 minutes: the page goes to the **secondary**.
3. Not acknowledged within 30 minutes, or any SEV1: the **SRE lead** is paged.
4. Anyone can escalate at any point. Escalating early is never wrong.

## Running an incident

- **Mitigate first.** Roll back, fail over, scale or shed load to stop the bleeding, then find the root cause.
- **One incident commander** for SEV1 and SEV2. They coordinate and decide; they don't debug.
- **Write it down as you go** in the incident channel: what you saw, what you tried, what changed. This becomes the postmortem timeline.
- **The AI triage summary is a starting point.** It lists its evidence and the matching runbook. Check the evidence before acting on a suggestion; the summary never acts by itself (ADR-0003).

## Handover

Rotations are one week, handed over on a fixed weekday. The outgoing primary writes a short handover note:

- Open incidents and their state
- Alerts that fired and whether they were useful
- Tickets left open and anything due before the next handover
- Budget status per SLO (from the dashboard)

## Keeping on-call healthy

- Target: no more than two pages per shift on average. More than that is a signal to fix alerts or reliability, tracked in the monthly review.
- Pages outside working hours earn time off in lieu.
- Every page gets a quick review: was it real, was it actionable, was the runbook useful? Fix what wasn't.
