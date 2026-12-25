"""A Claude Project thread works without the SessionStart hook.

Threads skip .claude/settings.json hooks, so nothing may depend on
scripts/cloud-session-start.sh having run: the tool-running make targets install
the git hooks on first use (but never where `pre-commit install` refuses), every
script that needs Docker starts it through scripts/docker-up.sh before its first
docker command, and ci.yml has one stable `unit` check over the Python matrix.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_INSTALL = "pre-commit install --hook-type pre-commit --hook-type commit-msg"
_PUSH_INSTALL = "scripts/independent-review.sh install-hook"
_DOCKER_SCRIPTS = ("scripts/stack.sh", "scripts/ephemeral_stack.sh",
                   "scripts/fleet_ephemeral.sh", "scripts/fleet_unaware_ephemeral.sh",
                   "scripts/checks/image-build.sh")

pytestmark = pytest.mark.skipif(shutil.which("make") is None or shutil.which("git") is None,
                                reason="needs make and git")


def _env(**extra):
    env = {k: v for k, v in os.environ.items()
           # MAKELEVEL and MAKEFLAGS: under `make dod` the inner make prints its folder too.
           if k != "GITHUB_ACTIONS" and not k.startswith(("GIT_", "MAKE"))}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CEILING_DIRECTORIES": "/"}, **extra)
    return env


def _dry_run(cwd, target, **extra):
    shutil.copy(_ROOT / "Makefile", cwd / "Makefile")
    return subprocess.run(["make", "-n", target], cwd=cwd, env=_env(**extra),
                          capture_output=True, text=True, check=True).stdout


def _dry_run_test(cwd, **extra):
    out = _dry_run(cwd, "test", **extra)
    assert "pytest" in out, out
    return _INSTALL in out


def _git_init(path, origin=None):
    subprocess.run(["git", "init", "-q", str(path)], env=_env(), check=True)
    if origin:
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", origin],
                       env=_env(), check=True)


def test_a_fresh_clone_installs_the_hooks_on_first_tool_target(tmp_path):
    _git_init(tmp_path)
    assert _dry_run_test(tmp_path)


def test_installed_hooks_are_not_installed_again(tmp_path):
    _git_init(tmp_path)
    (tmp_path / ".git" / "hooks" / "commit-msg").write_text("#!/bin/sh\n")
    assert not _dry_run_test(tmp_path)


def test_github_actions_never_installs_hooks(tmp_path):
    _git_init(tmp_path)
    assert not _dry_run_test(tmp_path, GITHUB_ACTIONS="true")


def test_core_hookspath_is_left_to_the_developer(tmp_path):
    # pre-commit refuses to install with core.hooksPath set; the target must not fail on it.
    _git_init(tmp_path)
    subprocess.run(["git", "-C", str(tmp_path), "config", "core.hooksPath",
                    str(tmp_path / "my-hooks")], env=_env(), check=True)
    assert not _dry_run_test(tmp_path)


def test_a_tree_that_is_not_a_git_checkout_skips_the_install(tmp_path):
    # A ZIP download or a `git archive` export: there is no repository to install into.
    assert not _dry_run_test(tmp_path)


@pytest.mark.parametrize("target", (
    "setup", "test", "test-contract", "test-contract-ci", "test-e2e", "test-e2e-local",
    "test-e2e-replay", "streams-ephemeral", "fleet-ephemeral", "fleet-unaware-ephemeral",
    "hooks", "types", "lint", "audit", "sast", "check", "docs", "dod", "build", "package"))
def test_every_target_that_commits_or_tests_installs_the_pre_push_hook(tmp_path, target):
    # Also when the commit hooks are there already: it repairs an old pre-push hook.
    _git_init(tmp_path)
    (tmp_path / ".git" / "hooks" / "commit-msg").write_text("#!/bin/sh\n")
    out = _dry_run(tmp_path, target)
    assert out.index(_PUSH_INSTALL) == 0, out
    assert _PUSH_INSTALL not in _dry_run(tmp_path, target, GITHUB_ACTIONS="true")


@pytest.mark.parametrize("owner,installed", (("pedro-angel", True), ("someone", False)))
def test_the_pre_push_hook_goes_into_a_clone_of_this_repository_not_of_a_fork(
        tmp_path, owner, installed):
    # The hook needs a signed-in `gh`, which a contributor may not have.
    _git_init(tmp_path, f"https://github.com/{owner}/mcp-for-kibana.git")
    (tmp_path / "scripts").mkdir()
    shutil.copy(_ROOT / "scripts" / "independent-review.sh", tmp_path / "scripts")
    shutil.copy(_ROOT / "Makefile", tmp_path / "Makefile")
    subprocess.run(["make", "git-hooks"], cwd=tmp_path, env=_env(), check=True)
    hook = tmp_path / ".git" / "hooks" / "pre-push"
    assert hook.exists() == installed
    if installed:
        assert os.access(hook, os.X_OK) and "independent-review.sh pre-push" in hook.read_text()


@pytest.mark.parametrize("code,said", ((0, False), (129, True)))
def test_setup_says_when_git_is_too_old_for_the_review_script(tmp_path, code, said):
    # 129 is git's exit code for an option it does not know.
    stub = tmp_path / "bin"
    stub.mkdir()
    for name, body in (
            ("uv", "exit 0"),
            ("git", f'case "$1" in --attr-source=*) exit {code} ;; version) echo git version 2.39.5 ;;'
                    " *) exit 1 ;; esac")):
        (stub / name).write_text(f"#!/bin/sh\n{body}\n")
        (stub / name).chmod(0o755)
    shutil.copy(_ROOT / "Makefile", tmp_path / "Makefile")
    env = _env(GITHUB_ACTIONS="true", PATH=f"{stub}:{os.environ['PATH']}")
    out = subprocess.run(["make", "setup"], cwd=tmp_path, env=env,
                         capture_output=True, text=True, check=True).stdout
    assert ("install git 2.41 or newer" in out and "git version 2.39.5" in out) == said, out


def _code_lines(text):
    return [line for line in text.splitlines() if not line.lstrip().startswith("#")]


@pytest.mark.parametrize("script", _DOCKER_SCRIPTS)
def test_each_docker_script_starts_docker_before_its_first_docker_command(script):
    lines = _code_lines((_ROOT / script).read_text())
    up = next((i for i, line in enumerate(lines) if "docker-up.sh" in line), None)
    first = next(i for i, line in enumerate(lines) if re.search(r"\bdocker (compose|build|run|ps|info)\b", line))
    assert up is not None and up < first, (
        f"{script} must call scripts/docker-up.sh before its first docker command")


def test_stack_up_starts_docker():
    text = (_ROOT / "scripts" / "stack.sh").read_text()
    branch = re.search(r"^  up\)\n(.*?)^\s*;;", text, re.M | re.S)
    assert branch and "scripts/docker-up.sh" in "\n".join(_code_lines(branch.group(1)))


def test_docker_up_is_a_no_op_outside_a_cloud_vm():
    env = _env(CLAUDE_CODE_REMOTE="", PATH="/nonexistent")
    result = subprocess.run(["/bin/bash", str(_ROOT / "scripts" / "docker-up.sh")],
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == result.stderr == ""


def test_checks_has_one_stable_unit_check_over_the_python_matrix():
    workflow = (_ROOT / ".github" / "workflows" / "ci.yml").read_text()
    job = re.search(r"^  [\w-]+:\n    name: unit\n((?:    .*\n|\s*\n)+)", workflow, re.M)
    assert job, "ci.yml needs a job named `unit` (one stable result, which `ci` needs)"
    body = job.group(1)
    assert "if: always()" in body and re.search(r"needs: \[unit\]", body)
    assert '[ "$RESULT" = "success" ]' in body
