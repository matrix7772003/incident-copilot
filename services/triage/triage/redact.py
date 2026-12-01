"""Strip secrets and personal data from text before it leaves the service (docs/adr/0003)."""

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("[REDACTED_KEY]", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("[REDACTED_KEY]", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("[REDACTED_KEY]", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("[REDACTED_JWT]", re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")),
    ("Bearer [REDACTED]", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)),
    ("[REDACTED_EMAIL]", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("[REDACTED_IP]", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("[REDACTED_IP]", re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}\b")),
]

# key=value or "key": "value" pairs whose key names a secret.
_SECRET_FIELD = re.compile(
    r"""(?P<key>["']?(?:password|passwd|secret|token|api[_-]?key|authorization|cookie)["']?"""
    r"""\s*[:=]\s*)(?P<value>(?:(?:Bearer|Basic|Token)\s+)?(?:"[^"]*"|'[^']*'|[^\s,;}&]+))""",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    text = _SECRET_FIELD.sub(lambda m: m.group("key") + "[REDACTED]", text)
    for replacement, pattern in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
