"""Dependabot can match every runtime dependency to uv.lock.

Dependabot's uv parser names a requirement with extras `name[extra]`, finds no
package of that name in uv.lock and reports "No update possible" (its job log of
2026-12-18 skipped kibana-py 0.10.0 so). A bare requirement of the same package,
with the same floor, is what it matches to the lock.
"""

import re
import tomllib
from pathlib import Path

_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"
# PEP 508 without markers or URLs, which [project].dependencies does not use.
_REQUIREMENT = re.compile(r"^([A-Za-z0-9._-]+)\s*(\[[^\]]*\])?\s*([^;@]*)$")


def _runtime_requirements():
    data = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))
    parsed = []
    for line in data["project"]["dependencies"]:
        match = _REQUIREMENT.match(line)
        assert match, f"{line!r} is not a plain requirement: extend _REQUIREMENT"
        name, extras, spec = match.groups()
        parsed.append((re.sub(r"[-_.]+", "-", name).lower(), extras, spec.replace(" ", "")))
    return parsed


def test_every_dependency_with_extras_is_also_declared_bare_with_the_same_floor():
    requirements = _runtime_requirements()
    bare = {name: spec for name, extras, spec in requirements if not extras}
    with_extras = [(name, extras, spec) for name, extras, spec in requirements if extras]
    assert with_extras, "no dependency with extras left: drop this test and the bare duplicate"
    for name, extras, spec in with_extras:
        assert name in bare, (
            f"{name}{extras}{spec} has extras, so Dependabot cannot match it to uv.lock: "
            f'add "{name}{spec}" to [project].dependencies'
        )
        assert bare[name] == spec, (
            f'"{name}{bare[name]}" and "{name}{extras}{spec}" disagree: give both the same floor'
        )
