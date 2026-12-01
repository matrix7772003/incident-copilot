# Postmortem: <short title>

> Blameless: this document is about how the system and our processes allowed the incident, not about who did what. Name roles, not people, in the analysis.

| | |
|---|---|
| Date of incident | YYYY-MM-DD |
| Severity | SEV1 / SEV2 / SEV3 |
| Duration | Start to full recovery, with time zone |
| Author | |
| Status | Draft / In review / Final |

## Summary

Two or three sentences: what broke, who was affected, how it was fixed.

## Impact

- **Users**: who was affected and how (errors, slow responses, missing data).
- **SLO**: which SLOs burned, and how much of each 30-day error budget this incident spent.
- **Other**: support tickets, revenue, data, anything else.

## Timeline

Times with time zone. Include detection, every key decision and the recovery.

| Time | Event |
|---|---|
| | First user impact |
| | Alert fired |
| | Acknowledged |
| | Triage summary posted |
| | Mitigation started |
| | Recovered |

## Detection

How did we find out? Did the right alert fire at the right severity? How long from first impact to the alert, and from the alert to a human acting?

## Contributing factors

What conditions together allowed this to happen? Usually more than one. Avoid stopping at "human error": ask what made the mistake easy to make and hard to catch.

## What went well

## What went badly

## Where we got lucky

## Action items

Each item has one owner and a due date. Prefer items that prevent a whole class of failure over one-off fixes.

| Action | Type (prevent / detect / mitigate) | Owner | Due | Ticket |
|---|---|---|---|---|
| | | | | |

## Supporting material

Dashboards, queries, log excerpts, the AI triage summary (if one was posted) and whether it helped.
