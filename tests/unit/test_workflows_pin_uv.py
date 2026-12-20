"""Every workflow installs the same pinned, checksum-verified uv.

The jobs used to run `curl -LsSf https://astral.sh/uv/install.sh | sh`: whatever
uv and installer astral.sh served that minute, unverified. Each workflow now
installs uv through SHA-pinned astral-sh/setup-uv with a version and a sha256 it
must match (`require-checksums`), taken from the workflow's `env` block.
"""

import re
from pathlib import Path

_WORKFLOWS = sorted((Path(__file__).resolve().parents[2] / ".github" / "workflows").glob("*.yml"))
# At any indent, so a job-level override is counted and refused, not missed.
_VERSION = re.compile(r'^ *UV_VERSION: "?([^"\n]*)"?$', re.MULTILINE)
_SHA256 = re.compile(r'^ *UV_SHA256: "?([^"\n]*)"?$', re.MULTILINE)
_WORKFLOW_VERSION = re.compile(r'^  UV_VERSION: "\d+\.\d+\.\d+"$', re.MULTILINE)
_WORKFLOW_SHA256 = re.compile(r'^  UV_SHA256: "[0-9a-f]{64}"$', re.MULTILINE)
_SETUP = re.compile(
    r"uses: astral-sh/setup-uv@[0-9a-f]{40} # v[\d.]+\n"
    r"        with:\n"
    r"          version: \$\{\{ env\.UV_VERSION \}\}\n"
    r"          checksum: \$\{\{ env\.UV_SHA256 \}\}\n"
    r"          require-checksums: true\n"
    r"          enable-cache: false\n"
)


def test_no_workflow_pipes_an_installer_into_a_shell():
    for path in _WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"curl[^\n|]*\|\s*(?:ba)?sh", text), (
            f"{path.name} pipes a download into a shell: install uv with astral-sh/setup-uv "
            "and the workflow's UV_VERSION and UV_SHA256"
        )


def test_every_uv_install_is_pinned_and_checksummed():
    pins = {}
    for path in _WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        installs = text.count("astral-sh/setup-uv@")
        if not installs:
            continue
        assert len(_SETUP.findall(text)) == installs, (
            f"{path.name}: every astral-sh/setup-uv step takes version: ${{{{ env.UV_VERSION }}}}, "
            "checksum: ${{ env.UV_SHA256 }}, require-checksums: true and enable-cache: false"
        )
        version, sha = _VERSION.findall(text), _SHA256.findall(text)
        assert len(version) == 1 and len(sha) == 1, (
            f"{path.name}: set UV_VERSION and UV_SHA256 once, in the workflow's env block "
            "(a job-level override would install another uv)"
        )
        assert _WORKFLOW_VERSION.search(text) and _WORKFLOW_SHA256.search(text), (
            f"{path.name}: UV_VERSION and UV_SHA256 belong in the workflow-level env block"
        )
        pins[path.name] = (version[0], sha[0])
    assert len(pins) >= 3, pins
    assert len(set(pins.values())) == 1, f"the workflows pin different uv builds: {pins}"
