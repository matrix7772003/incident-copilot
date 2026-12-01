"""Post summaries to Slack and Discord incoming webhooks. Failures are logged, never raised."""

import logging

import httpx2

from .summary import Summary

log = logging.getLogger(__name__)

DISCORD_LIMIT = 2000
SLACK_LIMIT = 3900


EVIDENCE_ITEM_LIMIT = 200


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 15] + "\n...(truncated)"


def _fit(summary: Summary, bold: str, limit: int) -> str:
    """Shorten evidence first, so the next checks and the label always fit."""
    text = "\n".join(_lines(summary, bold, summary.evidence))
    if len(text) <= limit:
        return text
    evidence = [
        item if len(item) <= EVIDENCE_ITEM_LIMIT else item[: EVIDENCE_ITEM_LIMIT - 3] + "..."
        for item in summary.evidence
    ]
    kept = list(evidence)
    while kept:
        dropped = len(evidence) - len(kept)
        shown = kept + ([f"({dropped} more on the triage page)"] if dropped else [])
        text = "\n".join(_lines(summary, bold, shown))
        if len(text) <= limit:
            return text
        kept.pop()
    text = "\n".join(_lines(summary, bold, [f"({len(evidence)} items on the triage page)"]))
    return _truncate(text, limit)


def _lines(summary: Summary, bold: str, evidence: list[str]) -> list[str]:
    def b(text: str) -> str:
        return f"{bold}{text}{bold}"

    lines = [
        f"{b(f'[{summary.severity.upper()}] {summary.alert}')}: {summary.headline}",
        f"{b('Impact:')} {summary.impact}",
        f"{b('Likely cause:')} {summary.likely_cause}",
    ]
    if summary.confidence:
        lines.append(f"{b('Confidence:')} {summary.confidence}")
    if evidence:
        lines.append(b("Evidence:"))
        lines.extend(f"- {item}" for item in evidence)
    if summary.next_checks:
        lines.append(b("Next checks:"))
        lines.extend(f"{i}. {item}" for i, item in enumerate(summary.next_checks, 1))
    if summary.runbook:
        lines.append(f"{b('Runbook:')} {summary.runbook}")
    lines.append(f"_{summary.label}_")
    return lines


def slack_escape(text: str) -> str:
    """Slack's required escaping; also stops alert text from forming <!channel> pings."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_payload(summary: Summary) -> dict:
    # Escaping can lengthen text, so leave headroom before the hard cut.
    return {"text": _truncate(slack_escape(_fit(summary, "*", SLACK_LIMIT - 300)), SLACK_LIMIT)}


def discord_payload(summary: Summary) -> dict:
    return {
        "content": _fit(summary, "**", DISCORD_LIMIT),
        "allowed_mentions": {"parse": []},  # never ping @everyone from alert text
    }


def resolved_text(alert_name: str) -> str:
    return f"Resolved: {alert_name}"


async def _post(client: httpx2.AsyncClient, url: str, payload: dict, target: str) -> bool:
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        return True
    except httpx2.HTTPError as exc:
        log.warning("posting to %s failed: %s", target, type(exc).__name__)
        return False


async def send(
    client: httpx2.AsyncClient, summary: Summary, slack_url: str, discord_url: str
) -> list[str]:
    """Post to every configured target; return the targets that accepted it."""
    sent = []
    if slack_url and await _post(client, slack_url, slack_payload(summary), "slack"):
        sent.append("slack")
    if discord_url and await _post(client, discord_url, discord_payload(summary), "discord"):
        sent.append("discord")
    return sent


async def send_resolved(
    client: httpx2.AsyncClient, alert_name: str, slack_url: str, discord_url: str
) -> None:
    text = resolved_text(alert_name)
    if slack_url:
        await _post(client, slack_url, {"text": slack_escape(text)}, "slack")
    if discord_url:
        await _post(
            client, discord_url, {"content": text, "allowed_mentions": {"parse": []}}, "discord"
        )
