"""The release workflow installs what it published from PyPI.

release.yml validated the tag and the built wheel but never installed the
release a user gets. Its `verify-pypi` job runs scripts/checks/pypi-smoke.sh
after the publish: a fresh venv, `pip install mcp-for-kibana==<tag version>`
from PyPI, the server started over stdio and its tools listed.
"""

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _job(text, name):
    match = re.search(
        rf"^  {name}:\n(.*?)(?=^  [a-z][a-z-]*:\n|\Z)", text, re.MULTILINE | re.DOTALL
    )
    assert match, f"release.yml has no {name} job"
    return match.group(1)


def test_verify_pypi_runs_the_smoke_after_the_publish():
    job = _job((_ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"), "verify-pypi")
    assert re.search(r"^    needs: publish-pypi$", job, re.MULTILINE), job
    assert 'scripts/checks/pypi-smoke.sh "${GITHUB_REF#refs/tags/v}"' in job, job
    assert "id-token" not in job and "contents: write" not in job, "the check needs read only"


def test_the_smoke_installs_from_pypi_and_lists_tools():
    script = (_ROOT / "scripts/checks/pypi-smoke.sh").read_text(encoding="utf-8")
    assert "--index-url https://pypi.org/simple/" in script
    assert '"mcp-for-kibana==$VERSION"' in script
    assert "cd /" in script, "run off the checkout so only the installed package answers"
    assert "list_tools()" in script
