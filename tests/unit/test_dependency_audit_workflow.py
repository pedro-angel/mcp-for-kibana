"""The daily dependency audit runs the same install and audit as CI.

Advisories are published without a commit, so .github/workflows/dependency-audit.yml
audits main on a schedule. It is only worth its run if it audits what the `python`
job in checks.yml audits: the same `uv sync` line and the same `make audit` recipe.
"""

import re
from pathlib import Path

_WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
_SYNC = re.compile(r"^\s*(uv sync\b[^#\n]*?)\s*(?:#.*)?$", re.MULTILINE)


def _text(name):
    return (_WORKFLOWS / name).read_text(encoding="utf-8")


def test_the_audit_runs_daily_and_on_demand():
    text = _text("dependency-audit.yml")
    assert re.search(r'^\s*- cron: "\d+ \d+ \* \* \*"$', text, re.MULTILINE), text
    assert re.search(r"^\s*workflow_dispatch:", text, re.MULTILINE), text


def test_the_audit_installs_and_audits_as_the_python_job_does():
    audit = _text("dependency-audit.yml")
    checks = _text("checks.yml")
    python_job = checks.split("\n  python:\n", 1)[1].split("\n  unit:\n", 1)[0]
    assert _SYNC.findall(audit) == _SYNC.findall(python_job) == ["uv sync --group docs"]
    assert re.search(r"^\s*make audit$", audit, re.MULTILINE), audit
    assert re.search(r"^\s*make lint audit ", python_job, re.MULTILINE), python_job


def test_the_audit_token_only_reads():
    text = _text("dependency-audit.yml")
    assert re.search(r"^permissions:\n  contents: read\n", text, re.MULTILINE), text
