"""The project site's landing page (landing/index.html) says what this tree is.

The page is published from the release tag (`scripts/site.sh publish`), so it must be right in the
commit that gets tagged: a release that bumps the version without the page fails here, in the
release's own pull request. Between releases the page follows the tree like the README does, and
what the public site shows stays that of the last tag.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import kibana
import pytest

ROOT = Path(__file__).resolve().parents[2]
LANDING = ROOT / "landing"
SCRIPT = ROOT / "scripts" / "site.sh"

_spec = importlib.util.spec_from_file_location("check_facts", LANDING / "check_facts.py")
check_facts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_facts)


def _server():
    return check_facts.server_facts(lambda path: (ROOT / path).read_text())


def test_page_matches_this_tree():
    errors = check_facts.check_server((LANDING / "index.html").read_text(), _server())
    assert not errors, "update landing/index.html ('Releases' in AGENTS.md):\n" + "\n".join(errors)


def test_the_kibana_versions_are_the_supported_ones():
    # The checker reads them from README.md's sentence; the set itself is kibana-py's (D30).
    minors = sorted((m for m, _ in kibana.SUPPORTED_VERSIONS), key=lambda m: [int(n) for n in m.split(".")])
    assert _server()["kibana"] == " and ".join(minors), (
        "name the supported versions in README.md ('This server supports') and landing/index.html"
    )


@pytest.mark.parametrize("key", ["version", "kibana", "tools-total", "tier-write", "toolbox-tools:fleet"])
def test_an_outdated_fact_is_found(key):
    errors = check_facts.check_server((LANDING / "index.html").read_text(), {**_server(), key: "0.0.1"})
    assert any(e.startswith(f"{key}:") for e in errors), errors


@pytest.mark.parametrize("wrong", ["1 tools in", "1{right}"])
def test_an_outdated_description_is_found(wrong):
    page = (LANDING / "index.html").read_text()
    right = f"{_server()['tools-total']} tools in"
    assert page.count(right) == 1
    errors = check_facts.check_server(page.replace(right, wrong.format(right=right)), _server())
    assert errors and "description" in errors[0]


def test_an_outdated_version_in_the_description_is_found():
    page = (LANDING / "index.html").read_text()
    assert page.count("Install from PyPI.") == 1
    errors = check_facts.check_server(page.replace("Install from PyPI.", "Install 0.0.1 from PyPI."), _server())
    assert errors == ["version 0.0.1 appears on the page but is not a checked fact"]


# ---- scripts/site.sh and check_facts.py, against a local origin --------------------------------

STUDY = "studies/mcp-savings/study"
# Study data in the form of the real files, with the numbers the page shows:
# model: (cost ratio, its interval, time ratio, its interval, cost ratio of the cold runs).
MODELS = {
    "claude-haiku-5-5": (0.3062, (0.2931, 0.3175), 0.3458, (0.3312, 0.3629), 0.49),
    "claude-sonnet-5-5": (0.7618, (0.7333, 0.7911), 0.6823, (0.6688, 0.6913), 1.41),
    "claude-opus-5-5": (0.5619, (0.5472, 0.5877), 0.6199, (0.5761, 0.6591), 1.11),
}
STUDY_FILES = {
    f"{STUDY}/data/analysis.json": {
        "counted": 600,
        "ratios": {
            m: {
                "cost_usd": {"ratio": cost, "ratio_ci95": cost_ci},
                "time_s": {"ratio": time, "ratio_ci95": time_ci},
            }
            for m, (cost, cost_ci, time, time_ci, _) in MODELS.items()
        },
        "kibana_versions": {"values": ["9.5.5"]},
        "server_versions": {"with-mcp": {"values": ["0.4.0"]}},
    },
    # 7 of the 600 runs started cold: the first of each of the 6 cells, and one more.
    f"{STUDY}/data/exploratory.json": {
        "cold_start": {
            "cells": {str(i): {"cold": True, "others_at_floor": ["run"] if i == 0 else []} for i in range(6)},
            "ratios": {m: {"cold_cost_usd": v[4]} for m, v in MODELS.items()},
        }
    },
    f"{STUDY}/harness/mcp_savings.json": {"study": {"models": list(MODELS)}},
}


def _git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def _write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A clone with release v9.9.9 on main and a gh-pages branch with an older page and a study.

    The release holds this tree's page, checker and every source file the checker reads.
    """
    for name in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(name)
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.delenv("MCP_FOR_KIBANA_REPO", raising=False)
    monkeypatch.setenv("SITE_URL", (tmp_path / "live").as_uri())
    monkeypatch.setenv("SITE_ATTEMPTS", "1")
    (tmp_path / "live").mkdir()
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    _git(clone, "remote", "add", "origin", str(origin))

    _git(clone, "checkout", "-q", "--orphan", "gh-pages")
    _write(clone, {name: json.dumps(data) for name, data in STUDY_FILES.items()})
    _write(clone, {"index.html": "old page", ".nojekyll": "", f"{STUDY}/data/rows.jsonl": "the only copy"})
    _git(clone, "add", "-A")
    _git(clone, "commit", "-qm", "pages")
    _git(clone, "checkout", "-q", "--orphan", "main")
    _git(clone, "rm", "-rqf", ".")
    _write(clone, {"scripts/site.sh": SCRIPT.read_text()})
    _release(clone, "9.9.9")
    _git(clone, "push", "-q", "origin", "main", "gh-pages", "v9.9.9")
    return clone


def _release(clone, version, page=("", "")):
    """Commit and tag this tree as that version, with one text on the page replaced."""
    sources = {"README.md", "pyproject.toml", "src/kibana_mcp/config.py", "src/kibana_mcp/toolboxes/__init__.py"}
    sources |= {str(p.relative_to(ROOT)) for p in (ROOT / "src/kibana_mcp/toolboxes").glob("*/toolbox.py")}
    sources |= {"landing/README.md", "landing/check_facts.py", "landing/index.html"}
    files = {name: (ROOT / name).read_text() for name in sources}
    now = _server()["version"]
    for name, old in (("pyproject.toml", f'version = "{now}"'), ("landing/index.html", f'"version">{now}<')):
        assert files[name].count(old) == 1
        files[name] = files[name].replace(old, old.replace(now, version))
    assert page[0] in files["landing/index.html"]
    files["landing/index.html"] = files["landing/index.html"].replace(*page)
    _write(clone, files)
    _git(clone, "add", "-A")
    _git(clone, "commit", "-qm", version)
    _git(clone, "tag", "-a", f"v{version}", "-m", version)


def _site(clone, *args):
    return subprocess.run(
        [shutil.which("bash"), "scripts/site.sh", *args], cwd=clone, capture_output=True, text=True
    )


def _pages(clone):
    """{path: blob} of origin's gh-pages."""
    lines = _git(clone, "ls-remote", "origin", "refs/heads/gh-pages").split()
    _git(clone, "fetch", "-q", "origin", "gh-pages")
    rows = _git(clone, "ls-tree", "-r", lines[0]).splitlines()
    return {row.split("\t")[1]: row.split()[2] for row in rows}


def test_publish_copies_the_tags_files_and_leaves_the_rest(repo, tmp_path):
    before = _pages(repo)
    old = _git(repo, "rev-parse", "origin/gh-pages")
    (tmp_path / "live" / "index.html").write_bytes((repo / "landing" / "index.html").read_bytes())
    (repo / "landing" / "index.html").write_text("an edit nobody committed")

    run = _site(repo, "publish", "v9.9.9")

    assert run.returncode == 0, run.stderr
    after = _pages(repo)
    copied = {"README.md", "check_facts.py", "index.html"}
    assert {k: v for k, v in after.items() if k not in copied} == {
        k: v for k, v in before.items() if k not in copied
    }
    assert {k: after[k] for k in copied} == {k: _git(repo, "rev-parse", f"v9.9.9:landing/{k}") for k in copied}
    assert _git(repo, "rev-parse", "FETCH_HEAD^") == old
    assert _git(repo, "log", "-1", "--format=%(trailers:key=Refs,valueonly)", "FETCH_HEAD") == _git(
        repo, "rev-parse", "v9.9.9^{commit}"
    )

    again = _site(repo, "publish", "v9.9.9")
    assert again.returncode == 0 and "already has" in again.stdout
    assert _pages(repo) == after


@pytest.mark.parametrize(
    ("page", "error"),
    [
        (('tools-total">', 'tools-total">1'), "tools-total: page says"),
        (('"warm">593<', '"warm">594<'), "warm: page says '594', source says '593'"),
        (('"cold-costlier">Sonnet 5.5 and Opus 5.5<', '"cold-costlier">Opus 5.5<'), "cold-costlier: page says"),
        (('"time-ci:Opus 5.5">0.58', '"time-ci:Opus 5.5">0.57'), "time-ci:Opus 5.5: page says"),
        (('"study-server">0.4.0<', '"study-server">0.5.0<'), "study-server: page says"),
    ],
)
def test_publish_pushes_nothing_when_the_page_is_wrong(repo, page, error):
    _release(repo, "9.9.10", page=page)
    _git(repo, "push", "-q", "origin", "main", "v9.9.10")
    before = _pages(repo)
    run = _site(repo, "publish", "v9.9.10")
    assert run.returncode == 1 and "nothing was pushed" in run.stderr
    assert error in run.stdout
    assert _pages(repo) == before


def _published(repo, tmp_path):
    """The files of gh-pages after a publish, in a folder of their own."""
    _site(repo, "publish", "v9.9.9")
    _git(repo, "fetch", "-q", "origin", "gh-pages")
    _git(repo, "worktree", "add", "-q", "--detach", str(tmp_path / "pages"), "FETCH_HEAD")
    return tmp_path / "pages"


def test_the_checkers_self_test_passes_and_notices_a_lost_check(repo, tmp_path):
    checker = _published(repo, tmp_path) / "check_facts.py"
    run = [sys.executable, "-B", str(checker), "--self-test"]
    good = subprocess.run(run, capture_output=True, text=True)
    assert good.returncode == 0 and "self-test PASS" in good.stdout, good.stdout + good.stderr
    line = 'if f" {counts}" not in p.description:'
    assert line in checker.read_text()
    checker.write_text(checker.read_text().replace(line, "if False:"))
    bad = subprocess.run(run, capture_output=True, text=True)
    assert bad.returncode == 1 and "MISSED: description: wrong tools" in bad.stdout


def test_the_checker_reads_the_release_from_a_clone_or_from_github(repo, monkeypatch):
    asked = []

    def urlopen(url, timeout):
        asked.append(url)
        return io.BytesIO(b"from GitHub")

    monkeypatch.setattr(check_facts.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(check_facts, "HERE", repo.parent)  # a folder that is no clone
    assert 'version = "9.9.9"' in check_facts.server_reader(str(repo), "v9.9.9")("pyproject.toml")
    assert asked == []
    assert check_facts.server_reader(None, "v9.9.9")("pyproject.toml") == "from GitHub"
    assert asked == ["https://raw.githubusercontent.com/pedro-angel/mcp-for-kibana/v9.9.9/pyproject.toml"]
    with pytest.raises(SystemExit, match="tag v1.1.1 not found"):
        check_facts.server_reader(str(repo), "v1.1.1")


def test_the_page_names_one_version():
    page = (LANDING / "index.html").read_text()
    assert check_facts.page_tag(page) == f"v{_server()['version']}"
    with pytest.raises(SystemExit, match="must name one version"):
        check_facts.page_tag(page + '<span data-fact="version">0.0.1</span>')


def test_publish_says_when_the_live_page_does_not_follow(repo, tmp_path):
    (tmp_path / "live" / "index.html").write_text("old page")
    run = _site(repo, "publish", "v9.9.9")
    assert run.returncode == 1 and "pushed, but" in run.stderr


@pytest.mark.parametrize("tag", ["main", "v9.9", "9.9.9", "v9.9.9-rc1"])
def test_only_a_release_tag_is_published(repo, tag):
    run = _site(repo, "publish", tag)
    assert run.returncode == 1 and "is not a release tag" in run.stderr


def test_publish_refuses_a_tag_whose_page_is_missing_or_shows_another_version(repo):
    before = _pages(repo)
    _git(repo, "tag", "v9.9.10")  # the page still says 9.9.9
    _git(repo, "push", "-q", "origin", "v9.9.10")
    other = _site(repo, "publish", "v9.9.10")
    assert other.returncode == 1 and "does not show version 9.9.10" in other.stderr
    _git(repo, "rm", "-rq", "landing")
    _git(repo, "commit", "-qm", "no page")
    _git(repo, "tag", "v9.9.11")
    _git(repo, "push", "-q", "origin", "main", "v9.9.11")
    missing = _site(repo, "publish", "v9.9.11")
    assert missing.returncode == 1 and "has no landing/index.html" in missing.stderr
    assert _pages(repo) == before


def test_a_local_tag_that_differs_from_origins_is_refused(repo):
    before = _pages(repo)
    _git(repo, "commit", "-q", "--allow-empty", "-m", "later")
    _git(repo, "tag", "-f", "v9.9.9")
    run = _site(repo, "publish", "v9.9.9")
    assert run.returncode == 1 and "cannot fetch tag v9.9.9" in run.stderr
    assert _pages(repo) == before


def test_publish_refuses_an_older_release_and_a_tag_off_main(repo):
    _release(repo, "9.9.10")  # a newer one: sorts after 9.9.9 as a version, not as text
    _git(repo, "push", "-q", "origin", "v9.9.10")
    before = _pages(repo)
    older, off_main = _site(repo, "publish", "v9.9.9"), _site(repo, "publish", "v9.9.10")
    assert older.returncode == 1 and "not the newest release (v9.9.10)" in older.stderr
    assert off_main.returncode == 1 and "not on main" in off_main.stderr
    assert _pages(repo) == before


def test_check_compares_the_live_page_with_the_newest_release(repo, tmp_path):
    live = tmp_path / "live" / "index.html"
    live.write_text("old page")
    stale = _site(repo, "check")
    assert stale.returncode == 1 and "scripts/site.sh publish v9.9.9" in stale.stderr
    live.write_bytes((repo / "landing" / "index.html").read_bytes())
    fresh = _site(repo, "check")
    assert fresh.returncode == 0, fresh.stderr


def test_landing_holds_exactly_the_files_that_are_published():
    line = next(x for x in SCRIPT.read_text().splitlines() if x.startswith("FILES=("))
    tracked = _git(ROOT, "ls-files", "--cached", "--others", "--exclude-standard", "landing").splitlines()
    assert sorted(line[7:-1].split()) == sorted(t.removeprefix("landing/") for t in tracked)
