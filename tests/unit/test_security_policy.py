"""SECURITY.md names the release line people can report against: the current one."""

import re
import tomllib
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def test_the_supported_version_is_the_current_release_line():
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    line = ".".join(project["version"].split(".")[:2])
    policy = (_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    current = re.findall(r"^\| (\S+)\s*\| ✅", policy, re.MULTILINE)
    older = re.findall(r"^\| < (\S+)\s*\| ❌ Upgrade to (\S+)", policy, re.MULTILINE)
    assert current == [f"{line}.x"] and older == [(line, f"{line}.x")], (
        f"set the versions in SECURITY.md's table to {line}.x: pyproject.toml is at "
        f"{project['version']}"
    )
