"""Runbooks in the format described in runbooks/README.md, looked up by alert name."""

import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REQUIRED_SECTIONS = ["Symptoms", "Checks", "Mitigation", "Escalation"]

_CHECK_TITLE = re.compile(r"^\d+\.\s+\*\*(.+?)\*\*")
_FENCE_OPEN = re.compile(r"^(\s*)```(promql|logql)\s*$")
_FENCE_CLOSE = re.compile(r"^\s*```\s*$")


class RunbookError(ValueError):
    """A runbook file does not follow the required format."""


@dataclass(frozen=True)
class Query:
    language: str  # "promql" or "logql"
    check: str  # title of the numbered check the query belongs to
    text: str


@dataclass(frozen=True)
class Runbook:
    path: Path
    alert: str
    service: str
    slo: str
    severities: list[str]
    title: str
    sections: dict[str, str]
    queries: list[Query] = field(default_factory=list)

    @property
    def link(self) -> str:
        """Path as it appears in the repository, wherever the runbooks are mounted."""
        return f"runbooks/{self.path.name}"

    @property
    def check_titles(self) -> list[str]:
        titles = []
        for line in self.sections["Checks"].splitlines():
            match = _CHECK_TITLE.match(line.strip())
            if match:
                titles.append(match.group(1))
        return titles


def parse(path: Path) -> Runbook:
    text = path.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if not text.startswith("---") or len(parts) < 3:
        raise RunbookError(f"{path}: missing YAML front matter")
    front = yaml.safe_load(parts[1]) or {}
    for key in ("alert", "service", "slo", "severities"):
        if key not in front:
            raise RunbookError(f"{path}: front matter is missing {key!r}")

    body = parts[2]
    title_match = re.search(r"^# (.+)$", body, re.MULTILINE)
    sections: dict[str, str] = {}
    current = None
    for line in body.splitlines():
        heading = re.match(r"^## (.+)$", line)
        if heading:
            current = heading.group(1).strip()
            sections[current] = ""
        elif current is not None:
            sections[current] += line + "\n"

    found = [name for name in sections if name in REQUIRED_SECTIONS]
    if found != REQUIRED_SECTIONS:
        raise RunbookError(
            f"{path}: sections must be {', '.join(REQUIRED_SECTIONS)} in that order, "
            f"found {', '.join(found) or 'none'}"
        )

    return Runbook(
        path=path,
        alert=str(front["alert"]),
        service=str(front["service"]),
        slo=str(front["slo"]),
        severities=[str(s) for s in front["severities"]],
        title=title_match.group(1).strip() if title_match else str(front["alert"]),
        sections={name: sections[name].strip() for name in sections},
        queries=_queries(sections["Checks"]),
    )


def _queries(checks: str) -> list[Query]:
    queries: list[Query] = []
    check = ""
    lines = checks.splitlines()
    i = 0
    while i < len(lines):
        title = _CHECK_TITLE.match(lines[i].strip())
        if title:
            check = title.group(1)
        fence = _FENCE_OPEN.match(lines[i])
        if fence:
            block = []
            i += 1
            while i < len(lines) and not _FENCE_CLOSE.match(lines[i]):
                block.append(lines[i])
                i += 1
            text = textwrap.dedent("\n".join(block)).strip()
            queries.append(Query(language=fence.group(2), check=check, text=text))
        i += 1
    return queries


def load_all(directory: Path) -> dict[str, Runbook]:
    """Every runbook in the directory, keyed by alert name. README.md is skipped."""
    runbooks: dict[str, Runbook] = {}
    for path in sorted(directory.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        runbook = parse(path)
        if runbook.alert in runbooks:
            raise RunbookError(f"{path}: alert {runbook.alert!r} already has a runbook")
        runbooks[runbook.alert] = runbook
    return runbooks
