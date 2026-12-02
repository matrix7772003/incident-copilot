"""Rule-based summary, built from the same evidence when the model is unavailable."""

from .alerts import Alert
from .context import Evidence
from .runbooks import Runbook
from .summary import Summary


def _format_labels(labels: dict[str, str]) -> str:
    interesting = {k: v for k, v in labels.items() if k not in ("__name__", "job", "instance")}
    return ", ".join(f"{k}={v}" for k, v in sorted(interesting.items()))


def build(alert: Alert, runbook: Runbook | None, evidence: Evidence, reason: str) -> Summary:
    summary_text = alert.annotations.get("summary") or f"{alert.name} is {alert.status}"
    slo = alert.labels.get("sloth_slo") or (runbook.slo if runbook else "")

    items: list[str] = []
    for result in evidence.metrics:
        if result.error:
            items.append(f"{result.query.check}: query failed ({result.error})")
        elif not result.series:
            items.append(f"{result.query.check}: no data")
        else:
            top = "; ".join(
                f"{_format_labels(labels)} = {value:.4g}"
                if _format_labels(labels)
                else f"{value:.4g}"
                for labels, value in result.series[:3]
            )
            # A check written as a question reads better without a colon after it.
            separator = " " if result.query.check.endswith("?") else ": "
            items.append(f"{result.query.check}{separator}{top}")
    for line, count in evidence.top_log_lines(3):
        items.append(f"log x{count}: {line[:200]}")
    if not items:
        items.append("No evidence gathered: no runbook queries ran for this alert.")

    if runbook is not None:
        next_checks = runbook.check_titles[:3] or ["Follow the runbook's checks."]
    else:
        next_checks = ["No runbook is mapped to this alert: check the alert's source query."]

    impact = f"{alert.severity} alert"
    if slo:
        impact += f" on SLO {slo}"

    return Summary(
        alert=alert.name,
        severity=alert.severity,
        status=alert.status,
        source="rule-based",
        headline=summary_text,
        impact=impact + ".",
        likely_cause="Not assessed: the rule-based summary does not infer causes.",
        evidence=items,
        next_checks=next_checks,
        runbook=runbook.link if runbook else "",
        fallback_reason=reason,
    )
