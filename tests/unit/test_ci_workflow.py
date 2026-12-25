"""`ci`, the one check `main`'s ruleset requires, covers every job in ci.yml (D67).

The ruleset requires `ci` by name. It is only worth requiring if it needs every other
job in the workflow and fails unless each of them succeeded, so a job added without
joining `needs` would merge unchecked. GitHub reports a skipped or cancelled need as
such, and the job checks every result is `success`. Two jobs may be skipped, each only
where it has nothing to do: `review-gate` on main, where there is no pull request (D69),
and `publish-image` anywhere but on a push to main (D70).
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

_PUSH_TO_MAIN = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
_CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
_REVIEW_SCRIPT = _CI.parents[2] / "scripts" / "independent-review.sh"


def _workflow():
    return yaml.safe_load(_CI.read_text(encoding="utf-8"))


def test_ci_needs_every_other_job():
    jobs = _workflow()["jobs"]
    others = set(jobs) - {"ci"}
    needs = jobs["ci"]["needs"]
    assert set(needs) == others, (
        f"ci must need every other job in ci.yml: add {sorted(others - set(needs))}, "
        f"drop {sorted(set(needs) - others)}"
    )


def test_ci_always_runs_and_passes_only_on_all_success():
    ci = _workflow()["jobs"]["ci"]
    assert ci["if"] == "always()", "ci must run when a need failed, or the check never reports"
    assert ci.get("name", "ci") == "ci", "the ruleset requires the check by the name `ci`"
    assert ci["steps"][0]["env"]["NEEDS"] == "${{ toJSON(needs) }}"


def _ci_passes(event="pull_request", ref="refs/pull/1/merge", **results) -> bool:
    """Run the `ci` job's own script on these job results.

    Every job not named succeeded, except that `publish-image` runs on a push to main only.
    """
    assert shutil.which("jq"), "install jq: the `ci` job's script, run here, uses it"
    ci = _workflow()["jobs"]["ci"]
    needs = {job: {"result": "success"} for job in ci["needs"]}
    if (event, ref) != ("push", "refs/heads/main"):
        needs["publish-image"]["result"] = "skipped"
    needs |= {job.replace("_", "-"): {"result": result} for job, result in results.items()}
    env = {"PATH": os.environ["PATH"]}
    env |= {"NEEDS": json.dumps(needs), "EVENT": event, "REF": ref}
    run = ["bash", "-eo", "pipefail", "-c", ci["steps"][0]["run"]]
    return subprocess.run(run, env=env, capture_output=True).returncode == 0


def test_ci_passes_only_when_every_job_succeeded():
    assert _ci_passes()
    for result in ("failure", "cancelled", "skipped"):
        assert not _ci_passes(python=result), result
        assert not _ci_passes(review_gate=result), result


def test_ci_accepts_a_skipped_review_only_on_main():
    skipped = {"review_gate": "skipped"}
    for event in ("push", "workflow_dispatch"):
        assert _ci_passes(event, "refs/heads/main", **skipped)
        assert not _ci_passes(event, "refs/heads/main", python="skipped", **skipped)
        assert not _ci_passes(event, "refs/heads/main", review_gate="failure")
    # A manual run on a PR's branch reports `ci` on the PR head: it must not pass unreviewed.
    assert not _ci_passes("workflow_dispatch", "refs/heads/some-branch", **skipped)
    assert not _ci_passes("pull_request", "refs/heads/main", **skipped)


def test_ci_accepts_a_skipped_publish_everywhere_but_on_a_push_to_main():
    main = "refs/heads/main"
    assert _ci_passes("pull_request", publish_image="skipped")
    assert _ci_passes("workflow_dispatch", main, publish_image="skipped", review_gate="skipped")
    assert _ci_passes("push", main, publish_image="success", review_gate="skipped")
    assert not _ci_passes("push", main, publish_image="skipped", review_gate="skipped")
    for result in ("failure", "cancelled"):
        assert not _ci_passes("push", main, publish_image=result, review_gate="skipped")
        assert not _ci_passes("pull_request", publish_image=result)
    # The skip of one job never excuses another.
    assert not _ci_passes("pull_request", publish_image="skipped", image="skipped")


def test_pull_requests_and_main_run_ci_and_it_can_be_dispatched():
    on = _workflow()[True]  # YAML 1.1 reads the `on` key as True
    assert "pull_request" in on and "workflow_dispatch" in on
    assert on["push"]["branches"] == ["main"]


def test_no_other_workflow_runs_on_pull_requests():
    for path in sorted(_CI.parent.glob("*.y*ml")):
        if path == _CI:
            continue
        on = yaml.safe_load(path.read_text(encoding="utf-8"))[True]
        triggers = [on] if isinstance(on, str) else list(on or [])
        on_prs = [t for t in triggers if t.startswith("pull_request") or t == "merge_group"]
        assert not on_prs, (
            f"{path.name} runs on {on_prs}: move its jobs into ci.yml so `ci` covers them"
        )


def test_only_a_push_to_main_publishes_the_image():
    jobs = _workflow()["jobs"]
    publish = jobs["publish-image"]
    assert publish["if"] == _PUSH_TO_MAIN, "a pull request or manual run must not publish"
    assert publish["needs"] == ["image"], "only an image that built and booted is published"
    publishing = ("docker push", "docker login", "attest-build-provenance")
    for name, job in jobs.items():
        found = [p for p in publishing if p in yaml.safe_dump(job, width=10_000)]
        assert found == ([*publishing] if name == "publish-image" else []), (name, found)


def test_the_job_that_downloads_recordings_holds_no_secret():
    """An archived recording is a download from outside the commit (D73)."""
    job = _workflow()["jobs"]["recordings"]
    assert job["permissions"] == {"contents": "read"}
    assert "if" not in job, "a skipped check would let an unchecked archive through"
    text = yaml.safe_dump(job, width=10_000)
    assert "secrets." not in text and "github.token" not in text and "GH_TOKEN" not in text
    checkout, check = job["steps"]
    assert checkout["with"] == {"persist-credentials": False, "fetch-depth": 2}
    assert check["run"] == (
        "python3 scripts/experiment/recordings.py check --changed-since 'HEAD^1'"
    )


def test_the_published_image_is_the_smoke_tested_one():
    jobs = _workflow()["jobs"]
    saved = jobs["image"]["steps"]
    assert [s.get("run", "") for s in saved].index("make build") < len(saved) - 2
    upload, download = saved[-1], jobs["publish-image"]["steps"][0]
    assert upload["uses"].startswith("actions/upload-artifact@")
    assert download["uses"].startswith("actions/download-artifact@")
    assert upload["with"]["name"] == download["with"]["name"]
    # The same tag and file on both sides: built, saved, handed over, loaded and pushed.
    tag, file = "mcp-for-kibana:dev", "image.tar.gz"
    push = next(s["run"] for s in jobs["publish-image"]["steps"] if s.get("id") == "push")
    makefile = (_CI.parents[2] / "Makefile").read_text(encoding="utf-8")
    assert f"image-build.sh {tag}\n" in makefile and f"image-smoke.sh {tag}\n" in makefile
    assert f'docker save {tag} | gzip > "$RUNNER_TEMP/{file}"' in saved[-2]["run"]
    assert upload["with"]["path"] == "${{ runner.temp }}/" + file
    assert download["with"]["path"] == "${{ runner.temp }}"
    assert f'docker load --input "$RUNNER_TEMP/{file}"' in push
    assert re.findall(r"docker tag (\S+)", push) and set(re.findall(r"docker tag (\S+)", push)) == {tag}
    for step in saved[-2:]:
        assert step["if"] == _PUSH_TO_MAIN, step["name"]
    # The publishing job builds nothing and runs nothing from the repository.
    text = yaml.safe_dump(jobs["publish-image"], width=10_000)
    for other in ("actions/checkout", "docker build", "docker run", "make ", "scripts/"):
        assert other not in text, other


def _writes(permissions) -> bool:
    if isinstance(permissions, dict):
        return "write" in permissions.values()
    return permissions == "write-all"


def test_no_job_with_a_write_permission_runs_on_pull_requests():
    # Such a job counts as holding a secret (REVIEW.md, "Secrets and pull-request code").
    # test_no_other_workflow_runs_on_pull_requests covers the other workflows.
    workflow = _workflow()
    assert workflow["permissions"] == {}, "a job without `permissions` must get none"
    writing = {n: j for n, j in workflow["jobs"].items() if _writes(j.get("permissions"))}
    assert set(writing) == {"publish-image"}
    for name, job in writing.items():
        assert job.get("if") == _PUSH_TO_MAIN, f"{name} must run only on a push to main"
    assert _writes("write-all") and not _writes("read-all") and not _writes(None)


def test_a_manual_run_never_shares_a_push_runs_concurrency_group():
    assert "${{ github.event_name }}" in _workflow()["concurrency"]["group"]


def test_the_release_reads_only_the_push_run_of_the_tagged_commit():
    release = yaml.safe_load((_CI.parent / "release.yml").read_text(encoding="utf-8"))
    runs = [
        s["run"]
        for job in release["jobs"].values()
        for s in job.get("steps", [])
        if "--workflow ci.yml" in s.get("run", "")
    ]
    assert len(runs) == 1, runs
    for flag in ("--branch main", "--event push", '--commit "$GITHUB_SHA"'):
        assert flag in runs[0], f"release's ci check lacks {flag}: a manual run could decide it"


# `review-gate` is a review rule (AGENTS.md, "Merging a PR"). These tests pin
# what it accepts as proof of the independent review, and that it holds only its
# read-only job token.

_HEAD = "0123456789abcdef0123456789abcdef01234567"
_MARKER = f"<!-- independent-review: CLEAR {_HEAD} -->"
_APP = {"id": 1236702, "slug": "claude"}
# The footer Claude Code adds after a comment's text, as the API returns it.
_FOOTER = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"


def test_review_gate_runs_when_a_pr_gets_a_new_head_or_leaves_draft():
    on = _workflow()[True]  # YAML 1.1: on -> True
    assert set(on["pull_request"]["types"]) >= {
        "opened",
        "synchronize",
        "reopened",
        "ready_for_review",
    }
    assert "pull_request_target" not in on
    assert _workflow()["jobs"]["review-gate"]["if"] == "github.event_name == 'pull_request'"


def test_review_gate_holds_no_secret_and_checks_out_no_code():
    job = _workflow()["jobs"]["review-gate"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "read"}
    text = yaml.safe_dump(job)
    assert "secrets." not in text
    assert "actions/checkout" not in text
    assert [s["name"] for s in job["steps"]] == ["Find the CLEAR marker for this head"]
    step = job["steps"][0]
    assert step["env"]["HEAD"] == "${{ github.event.pull_request.head.sha }}"
    assert step["env"]["REVIEWER"] == "pedro-angel"
    assert step["env"]["REVIEW_APP_ID"] == "1236702"


def test_no_claude_credential_or_model_in_ci():
    text = _CI.read_text(encoding="utf-8")
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in text
    assert "claude-code-action" not in text
    workflow = yaml.safe_load(text)
    assert set(workflow) == {"name", True, "permissions", "concurrency", "env", "jobs"}
    assert set(workflow["env"]) == {"UV_VERSION", "UV_SHA256"}
    assert workflow["permissions"] == {}


def _comment(body: str, login: str = "pedro-angel", app=_APP, cid: int = 1) -> dict:
    return {
        "id": cid,
        "user": {"login": login},
        "performed_via_github_app": app,
        "body": body,
    }


def _gate(
    tmp_path, pages: list[list[dict]], head: str = _HEAD, origin="/nowhere"
) -> subprocess.CompletedProcess:
    """Run the step's script in bash, with `gh api` answering from `pages`.

    `origin` is the folder the repository's git address leads to.
    """
    assert shutil.which("jq"), "install jq: the `review-gate` job's script, run here, uses it"
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True)
    for n, page in enumerate(pages, start=1):
        (tmp_path / f"page{n}.json").write_text(json.dumps(page), encoding="utf-8")
    gh = bindir / "gh"
    gh.write_text(
        "#!/bin/bash\n"
        """case $2 in */compare/*) echo '{"status": "ahead"}'; exit ;; esac\n"""
        'page=$(sed -E "s/.*[?&]page=([0-9]+).*/\\1/" <<<"$2")\n'
        'f="$PAGES/page$page.json"\n'
        '[ -f "$f" ] && cat "$f" || echo "[]"\n',
        encoding="utf-8",
    )
    gh.chmod(0o755)
    script = tmp_path / "gate.sh"
    script.write_text(_workflow()["jobs"]["review-gate"]["steps"][0]["run"], encoding="utf-8")
    config = tmp_path / "gitconfig"
    config.write_text(
        f'[url "{origin}"]\n\tinsteadOf = https://github.com/o/r\n', encoding="utf-8"
    )
    env = {
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "LC_ALL": "C.UTF-8",
        "GIT_CONFIG_GLOBAL": str(config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GH_TOKEN": "t",
        "RUNNER_TEMP": str(tmp_path),
        "PAGES": str(tmp_path),
        "GITHUB_REPOSITORY": "o/r",
        "NUMBER": "7",
        "HEAD": head,
        "REVIEWER": "pedro-angel",
        "REVIEW_APP_ID": "1236702",
    }
    return subprocess.run(["bash", "-e", str(script)], env=env, capture_output=True, text=True)


def _refused(done: subprocess.CompletedProcess) -> bool:
    # The job's own error, not a crash: a missing tool or a script error exits otherwise.
    return done.returncode == 1 and "No independent review is CLEAR" in done.stdout


def test_review_gate_passes_on_the_marker_for_this_head(tmp_path):
    done = _gate(tmp_path, [[_comment(f"Checked: ...\n\n{_MARKER}\n")]])
    assert done.returncode == 0, done.stdout + done.stderr


def test_review_gate_finds_the_marker_past_the_first_page(tmp_path):
    first = [_comment("other", cid=n) for n in range(100)]
    assert _gate(tmp_path, [first, [_comment(_MARKER, cid=200)]]).returncode == 0


def test_review_gate_fails_on_another_author(tmp_path):
    assert _refused(_gate(tmp_path, [[_comment(_MARKER, login="someone")]]))


def test_review_gate_fails_on_another_app_or_none(tmp_path):
    other_app = _gate(tmp_path / "a", [[_comment(_MARKER, app={"id": 15368})]])
    no_app = _gate(tmp_path / "b", [[_comment(_MARKER, app=None)]])
    assert _refused(other_app)
    assert _refused(no_app)


def test_review_gate_fails_on_another_head(tmp_path):
    other = _MARKER.replace(_HEAD, "f" * 40)
    assert _refused(_gate(tmp_path, [[_comment(other)]]))


def test_review_gate_fails_without_a_marker(tmp_path):
    assert _refused(_gate(tmp_path, [[]]))
    assert _refused(_gate(tmp_path / "x", [[_comment("Verdict: CLEAR")]]))


def test_review_gate_fails_when_the_marker_does_not_end_the_comment(tmp_path):
    quoted = _comment(f"{_MARKER}\nmore text after it")
    blocking = _comment(_MARKER.replace("CLEAR", "BLOCKING"))
    assert _refused(_gate(tmp_path / "a", [[quoted]]))
    same_line = _comment(f"Checked: ... {_MARKER}")
    assert _refused(_gate(tmp_path / "b", [[blocking]]))
    assert _refused(_gate(tmp_path / "c", [[same_line]]))


def test_review_gate_passes_on_the_marker_before_the_claude_code_footer(tmp_path):
    # As posted: marker, a blank line, then the footer.
    body = f"Checked: ...\n\n{_MARKER}\n{_FOOTER}"
    assert _gate(tmp_path, [[_comment(body)]]).returncode == 0


def test_review_gate_fails_on_text_between_the_marker_and_the_footer(tmp_path):
    body = f"{_MARKER}\nmore text{_FOOTER}"
    assert _refused(_gate(tmp_path, [[_comment(body)]]))


def test_review_gate_removes_the_footer_only_once(tmp_path):
    body = f"{_MARKER}{_FOOTER}{_FOOTER}"
    assert _refused(_gate(tmp_path, [[_comment(body)]]))


def test_review_gate_fails_on_space_around_the_marker_on_its_line(tmp_path):
    assert _refused(_gate(tmp_path / "a", [[_comment(f"Checked: ...\n\n {_MARKER}")]]))
    assert _refused(_gate(tmp_path / "b", [[_comment(f"Checked: ...\n\n\t{_MARKER}{_FOOTER}")]]))


def test_review_gate_keeps_the_clear_on_a_clean_merge_of_main_by_mains_script(tmp_path):
    # scripts/test_independent_review.py covers what counts as a clean merge.
    supported = subprocess.run(["git", "--attr-source=HEAD", "version"], capture_output=True)
    assert supported.returncode == 0, "install git 2.41 or newer: the review script needs it"
    origin = tmp_path / "origin"
    origin.mkdir()
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        **{f"GIT_{who}_NAME": "t" for who in ("AUTHOR", "COMMITTER")},
        **{f"GIT_{who}_EMAIL": "t@example.com" for who in ("AUTHOR", "COMMITTER")},
    }

    def git(*args):
        run = ["git", "-C", str(origin), *args]
        done = subprocess.run(run, env=env, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(path, text):
        (origin / path).parent.mkdir(exist_ok=True)
        (origin / path).write_text(text, encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", path)
        return git("rev-parse", "HEAD")

    git("init", "-q", "-b", "main")
    git("config", "uploadpack.allowAnySHA1InWant", "true")
    commit("scripts/independent-review.sh", _REVIEW_SCRIPT.read_text(encoding="utf-8"))
    git("checkout", "-q", "-b", "topic")
    clear = commit("a.txt", "a")
    git("checkout", "-q", "main")
    commit("b.txt", "b")
    git("checkout", "-q", "topic")
    git("merge", "-q", "--no-edit", "main")
    merged = git("rev-parse", "HEAD")
    marked = [[_comment(_MARKER.replace(_HEAD, clear))]]
    done = _gate(tmp_path / "a", marked, merged, origin)
    assert done.returncode == 0, done.stdout + done.stderr
    assert _refused(_gate(tmp_path / "b", [[]], merged, origin))
    # The head's own copy of the script has no say.
    changed = commit("scripts/independent-review.sh", "exit 0\n")
    assert _refused(_gate(tmp_path / "c", marked, changed, origin))


def test_no_job_reads_a_secret_but_its_own_github_token():
    # Pull-request jobs run the pull request's code (REVIEW.md, "Secrets and pull-request code").
    for name, job in _workflow()["jobs"].items():
        others = re.findall(r"\bsecrets\b(?!\.GITHUB_TOKEN\b).*", yaml.safe_dump(job))
        assert not others, f"{name} reads {others}"


def test_zizmor_audits_the_workflows_at_a_pinned_tag_and_every_ignore_says_why():
    root = _CI.parents[2]
    config = yaml.safe_load((root / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    repo = next(r for r in config["repos"] if r["repo"].endswith("/zizmor-pre-commit"))
    assert re.fullmatch(r"v\d+\.\d+\.\d+", repo["rev"])
    # The args carry no filter such as --min-severity, and no config file ignores a finding.
    assert repo["hooks"] == [{"id": "zizmor", "args": ["--no-progress", "--offline"]}]
    configs = [f for d in (root, root / ".github") for f in d.glob("*zizmor.y*ml")]
    assert not configs, f"ignore a finding on its own line, not in {configs}"
    for path in [*_CI.parent.glob("*.y*ml"), root / ".github" / "dependabot.yml"]:
        for line in path.read_text(encoding="utf-8").splitlines():
            if "zizmor: ignore" in line:
                assert re.search(r"zizmor: ignore\[[\w,-]+\] \w+", line), f"{path.name}: {line}"
