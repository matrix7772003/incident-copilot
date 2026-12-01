"""Alertmanager webhook payload (version 4), parsed into typed objects."""

from datetime import datetime

from pydantic import BaseModel, Field


class Alert(BaseModel):
    status: str
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: datetime | None = None
    endsAt: datetime | None = None
    generatorURL: str = ""
    fingerprint: str = ""

    @property
    def name(self) -> str:
        return self.labels.get("alertname", "unknown")

    @property
    def severity(self) -> str:
        # Sloth sets sloth_severity; the SLO spec also sets severity.
        return self.labels.get("severity") or self.labels.get("sloth_severity") or "unknown"

    @property
    def firing(self) -> bool:
        return self.status == "firing"


class WebhookPayload(BaseModel):
    version: str = "4"
    groupKey: str = ""
    status: str = ""
    receiver: str = ""
    groupLabels: dict[str, str] = Field(default_factory=dict)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)
    externalURL: str = ""
    alerts: list[Alert] = Field(default_factory=list)


def incident_key(payload: WebhookPayload, alert: Alert) -> str:
    """One incident per alert group; falls back to the alert's fingerprint."""
    return payload.groupKey or alert.fingerprint or alert.name
