import asyncio

import httpx2
from conftest import DISCORD_URL, SLACK_URL, FakeBackends
from triage import notify
from triage.summary import Summary


def make_summary(**overrides) -> Summary:
    values = dict(
        alert="CheckoutApiHighErrorRate",
        severity="page",
        status="firing",
        source="ai",
        headline="5xx on /checkout <!channel>",
        impact="fast burn",
        likely_cause="payment provider & retries",
        evidence=["error ratio 0.043"],
        next_checks=["one", "two", "three"],
        confidence="medium",
        runbook="runbooks/checkout-api-availability.md",
        model="claude-opus-5-5",
    )
    values.update(overrides)
    return Summary(**values)


def test_slack_payload_is_escaped():
    text = notify.slack_payload(make_summary())["text"]
    assert "<!channel>" not in text
    assert "&lt;!channel&gt;" in text
    assert "payment provider &amp; retries" in text
    assert "*[PAGE] CheckoutApiHighErrorRate*" in text
    assert "AI-drafted (claude-opus-5-5)" in text


def test_discord_payload_blocks_mentions_and_fits_limit():
    payload = notify.discord_payload(make_summary(evidence=["x" * 500] * 20))
    content = payload["content"]
    assert payload["allowed_mentions"] == {"parse": []}
    assert len(content) <= notify.DISCORD_LIMIT
    # Evidence gives way first; the checks and the AI label always survive.
    assert "more on the triage page)" in content
    assert "x" * 201 not in content
    assert "**Next checks:**" in content and "3. three" in content
    assert content.rstrip().endswith("Check the evidence before acting._")


def test_short_summary_is_not_shortened():
    content = notify.discord_payload(make_summary())["content"]
    assert "- error ratio 0.043" in content
    assert "more on the triage page" not in content


def test_rule_based_label():
    s = make_summary(source="rule-based", fallback_reason="no API key", model="")
    assert "Rule-based summary (model unavailable: no API key)" in notify.slack_payload(s)["text"]


def send(backends: FakeBackends, slack: str, discord: str):
    async def run():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(backends)) as client:
            return await notify.send(client, make_summary(), slack, discord)

    return asyncio.run(run())


def test_sends_to_each_configured_target(backends):
    assert send(backends, SLACK_URL, DISCORD_URL) == ["slack", "discord"]
    assert [url for url, _ in backends.posts] == [SLACK_URL, DISCORD_URL]


def test_skips_unconfigured_and_survives_failures(backends):
    assert send(backends, "", "") == []
    assert send(backends, "https://slack.test/broken", "") == []  # 404 is logged, not raised
