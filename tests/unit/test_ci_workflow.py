"""`ci`, the one check `main`'s ruleset requires, covers every job in ci.yml (D67).

The ruleset requires `ci` by name. It is only worth requiring if it needs every other
job in the workflow and fails unless each of them succeeded, so a job added without
joining `needs` would merge unchecked. GitHub reports a skipped or cancelled need as
such, and the job checks every result is `success`.
"""

from pathlib import Path

import yaml

_CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"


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
    script = "\n".join(step.get("run", "") for step in ci["steps"])
    env = {k: v for step in ci["steps"] for k, v in step.get("env", {}).items()}
    assert "${{ join(needs.*.result, ' ') }}" in env.values()
    assert '[ "$r" = "success" ] || exit 1' in script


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
    steps = _workflow()["jobs"]["image"]["steps"]
    publishing = [s for s in steps if s.get("name", "").startswith(("Push", "Attest"))]
    assert len(publishing) == 2, publishing
    for step in publishing:
        assert "github.event_name == 'push'" in step["if"], (
            f"{step['name']}: a manual run must not publish the image again"
        )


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
