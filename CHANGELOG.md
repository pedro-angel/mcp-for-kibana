# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

New entries go under **[Unreleased]**; cutting a release moves them into a dated
version section.

## [Unreleased]

### Added

- **Large blocks of recorded runs are archived on a release.**
  `scripts/experiment/recordings.py` packs a block of `make test-e2e` runs into one file and
  writes the manifest (with its SHA-256) and the summary that a pull request holds instead
  of the runs. It refuses JSON keys outside a fixed list, text under keys that are not meant
  for text, credentials, and numbers that the transcripts do not give. `make
  recordings-check` and a new `recordings` job in `ci.yml` check the published file against
  both, and `make dod` does so before its quick GO, with a local copy until the file is
  published. A pull request still holds up to 10 recorded runs as text, now with lines of at
  most 2,000 characters, which `recordings.py fold` makes without loss. All runs already in
  the repository stay as they are (D73).
- **The checks of a pull request run before the push.** `scripts/independent-review.sh`
  hands a commit to the independent review, exports it for the reviewer, checks the
  report, posts the CLEAR comment and re-runs only the `Independent review` check. A
  new pull request is opened from the issue that holds that comment, so its first CI
  run finds it. `make dod` runs its fast checks first, stops there when one fails, and
  otherwise records a quick GO, which is enough to start the review while the slow
  suites run. At the end it records its GO for the commit, and a git pre-push hook, which
  the make targets install except in a clone of a fork, refuses a push to a branch
  with an open pull request without that GO and a CLEAR. A head that only merges `main`
  into a CLEAR head, without a conflict, keeps it. The reviewer's report lists the
  review-rule changes, and the PR template asks for them. A pull request holds at most
  10 recorded runs, because the review reads every changed file in full (D71). `make setup` says when
  `jq` is missing or git is older than 2.41; the unit tests need both.
- **`ci` checks for the independent review's CLEAR comment.** A new
  `review-gate` job in `ci.yml` passes only when `pedro-angel` posted, through
  the Claude GitHub App, a comment ending in a CLEAR marker for the PR's exact
  head commit, so every push needs a new one. `AGENTS.md` and `REVIEW.md`
  describe the review and add rules for CI secrets, public text and security
  issues (D69). The reviewer agent only reads files and no longer runs code. A
  manual `ci.yml` run on a branch other than `main` always fails `ci`, because it
  has no pull request to check.
- **zizmor audits the workflows.** The scanner runs as a pre-commit hook and in
  CI. Its first findings are fixed: checkouts do not persist the job's token,
  the image push reads its values from environment variables instead of
  templates, and Dependabot waits 7 days before it proposes a new release
  (security updates do not wait).

- **The release installs itself from PyPI.** `release.yml` validated the tag and
  the built wheel but never installed what it published. Its new `verify-pypi` job
  runs `scripts/checks/pypi-smoke.sh <version>` after the publish: a fresh venv,
  `pip install mcp-for-kibana==<version>` from PyPI (retried while PyPI starts
  serving the files), the server started over stdio off the checkout, and its tools
  listed. Run by hand against 0.7.0, it listed 27 tools.

- **The project site's landing page is kept with the code.** Its source is now in `landing/`, a
  unit test fails when its version, Kibana versions or tool counts differ from the code, and
  `scripts/site.sh publish` copies it from the release tag to the site after each release, then
  compares the live page with it. `AGENTS.md` lists the steps of a release (D78).

### Changed

- **Calls that can wait for Elastic's package registry get a 60 s timeout.** Kibana asks the
  registry inside some requests and waits for it without a limit, so a slow registry made them
  fail at the client's 10 s while Kibana went on. `list_packages`, `list_package_categories`,
  `get_package`, `uninstall_package`, the package lookups of `install_package`, the create,
  update and delete of a package policy, `create_agent_policy` and `update_agent_policy` without
  monitoring, the create, update, delete and test run of a synthetic monitor, and
  `update_synthetic_private_location` now wait up to 60 s, as package installs already did. Every
  other call keeps 10 s (D77, which amends D68).

- **The independent review checks what the reviewer read.** `scripts/independent-review.sh`
  takes it from the reviewer's log: a review is CLEAR only when every line of the diff, of
  `REVIEW.md` and of each changed file came back, and the reviewer is resumed, at most
  twice, for lines it left out. The "Checked" line of the CLEAR comment names only that. A
  head that only merges `main` into a CLEAR head is pushed only when the CLEAR commit has
  its full GO, the export also renames `AGENTS.md`, and the pre-push hook asks for git 2.41
  only on a branch with an open pull request. The review rules now include the "Public text
  and security issues" section of `AGENTS.md`, and `CODEOWNERS` names their files (D72).

- **The independent review checks the grade of each finding.** A rule of `REVIEW.md` whose
  breach blocks says so in its last sentence, a finding names the rule it applies, and
  `scripts/independent-review.sh` refuses a review that grades a breach of such a rule
  lower. The script names the model of each reviewer. `withdraw` also deletes the
  CLEAR comment, `hand-over` prints which files the change touches, and a head that only
  merges `main` can be pushed with a full GO of its own. A new rule, "No new bugs", names what
  the severity text already said, and the reviewer reads callers and tests in full. A new run
  of `make dod` on a commit replaces the record of the earlier one (D74).

- **Faults in the shared review script are corrected in its shared version.** `REVIEW.md` has
  a new rule, "Shared review script", that says how a review grades a fault in an unchanged copy
  of `scripts/independent-review.sh` and its test. `AGENTS.md` says that a pull request with a
  blocking fault in such a copy waits for a new copy, and the merge gate has a step that compares
  both files with the shared version when a pull request changes one of them (D75).

- **Two reviewers read every change, and a finding can be read again.**
  `scripts/independent-review.sh` runs one reviewer on Claude Opus and one on Claude Sonnet,
  side by side and without each other's report. A review is CLEAR only when both reports
  are, and one that is BLOCKING blocks. When the author holds that a blocking finding is wrong,
  the new command `recheck` has two judges, on the same two models, read the code for it; the
  finding no longer blocks when both answer and neither says that it is right. The CI job that
  runs the pre-commit hooks has a limit of 20 minutes, up from 10, because the script's tests
  take longer (D76).

- **The check of archived recordings says more exactly what it accepts.** In
  `scripts/experiment/recordings.py`, a tool call's id, an object's id or a model's name is a
  JSON key only under the keys that `recording_keys.json` now lists for it under `ids`;
  `user` holds only a count and `owner` only `cases`, or null; and a changed
  `recording.json` is refused outside `scripts/experiment/runs/claude-e2e/<block>/`. A download that fails or is
  cut off is tried three times, and the refusal then says how to publish the file or name a
  local copy. A smaller file that arrives whole is refused at once as another file than the
  manifest names. A line that is too long is refused with the fix for that file (`fold`,
  `pack` or the program that writes it), and a block that already holds `SUMMARY.md` with
  what to do about it. Every run recorded so far still passes (D73).

- **The source package on PyPI no longer contains the experiments and the tests.** It
  shrinks from 26 MB to 0.8 MB. The scripts and recorded runs of `scripts/experiment` stay
  in the repository, and so do the tests, which need the runs and git. The wheel is
  unchanged.
- **`SECURITY.md` names the current release line as supported.** It still said
  `0.1.x`; it now says `0.7.x`, and a unit test ties it to the version in
  `pyproject.toml`.

- **The container image is built and published by two CI jobs.** `image` builds and
  smoke-tests it with read access only, on pull requests and `main`. The new
  `publish-image` job runs only on a push to `main`: it takes the image that `image`
  saved, pushes it to GHCR and attests it, so the published image is still the
  tested one. `ci` accepts that job's skip everywhere else, and a unit test keeps
  every job with a write permission off pull requests (D70).

- **One workflow, one required check: `ci`.** The jobs of `checks.yml` and
  `integration.yml` now live in `.github/workflows/ci.yml` (with
  `workflow_dispatch`), no job renamed, and a new `ci` job runs `if: always()`,
  needs every other job and passes only if all of them succeeded, so `main`'s
  ruleset can require `ci` alone, a name that does not change when jobs are
  added or renamed (D67). `tests/unit/test_ci_workflow.py` keeps `needs` complete and no other
  workflow on pull requests. The release workflow checks the `ci.yml` push run of the tagged
  commit, and `REVIEW.md` and `AGENTS.md` name the new check. A manual run
  (`workflow_dispatch`, which now also covers the image job) neither publishes the
  image nor cancels the push run of the same commit. The uv pin test now
  also refuses a job-level `UV_VERSION` or `UV_SHA256` and requires
  `enable-cache: false`.

- **The `otel` extra no longer installs the gRPC exporter.** It pulled
  `opentelemetry-exporter-otlp-proto-grpc` and `grpcio` only because kibana-py's
  import failed without them once the OpenTelemetry SDK was present
  (pedro-angel/kibana-py#68). kibana-py guards that import since 0.6.2; on 0.10.1 a
  fresh venv with the SDK and the HTTP exporter only imports `kibana` and the
  server. The dev group drops it too, and a unit test imports `kibana` and the server with
  the SDK present and gRPC blocked.

- **The Fleet seed says which agent is not online.** When `scripts/fleet_stack.sh`
  waited about 5 minutes and fewer than two agents were online, it printed only
  "only 1/2 fleet agents online after wait" (contract on 9.5.7, PR 55). It now
  prints Fleet's status counts and one line per agent (status, last check-in and
  its message, policy, version) and names both containers to read logs from.

- **Slow Fleet installs get a 60 s timeout.** `install_package`, and
  `create_agent_policy` or `update_agent_policy` when the resulting policy has
  monitoring on, passed or already stored (Kibana installs or upgrades `elastic_agent` inside the request), used the
  client's 10 s timeout; `elastic_agent` took 10.9 s on 9.4.9 and 9.1 s on 9.5.6.
  Those calls now wait up to 60 s (D68).

- **kibana-py 0.11.0: Kibana 9.5.9, and fastmcp 4.2.11.** `uv.lock` moves kibana-py from 0.10.1
  to 0.11.0, which moves the supported 9.5 pin from 9.5.8 to 9.5.9, so the CI contract matrix
  now runs 9.6.0 and 9.5.9. The newest supported version is still 9.6.0, so the stack pins stay
  there; the docs and decision D30 name the new set. kibana-py now refuses an empty selection in
  Fleet's bulk agent actions, which the tools here already did. fastmcp (and fastmcp-slim) moves
  from 4.2.10 to 4.2.11, a release with upstream security fixes, and truststore, which the
  Docker image gets through fastmcp, from 0.10.4 to 0.10.5 (from Dependabot PR 97).

- **OpenTelemetry 1.46.2, mypy 2.5.0 and other tool bumps.** `uv.lock` moves
  opentelemetry-sdk and opentelemetry-exporter-otlp-proto-http (the `otel` extra)
  from 1.46.1 to 1.46.2, and the development tools ruff 0.17.7 to 0.17.8, mypy
  2.4.1 to 2.5.0, import-linter 2.17 to 2.18 and myst-parser 5.2.0 to 5.2.1 (from
  Dependabot PR 76). The Docker image's runtime packages move with them:
  opentelemetry-api 1.46.2 and markdown-it-py 4.4.0, both through fastmcp.

### Fixed

- **Dependabot can match kibana-py to `uv.lock`.** Dependabot's uv parser names a
  requirement with extras `kibana-py[async]`, finds no such package in `uv.lock`
  and reported "No update possible"; its run of 2026-12-18 skipped kibana-py 0.10.0.
  `pyproject.toml` now also declares `kibana-py>=0.9.0`, the name it matches to the
  lock, and `tests/unit/test_dependabot_sees_dependencies.py` requires a bare line
  with the same floor for every runtime dependency with extras.

### Security

- **CI installs a pinned, checksum-verified uv.** Every workflow job ran
  `curl -LsSf https://astral.sh/uv/install.sh | sh`, so it installed whatever uv
  and installer astral.sh served at that moment, unverified. The jobs now use
  `astral-sh/setup-uv` pinned to a commit SHA with uv 0.14.0 and its sha256
  (`require-checksums: true`), set once per workflow in `env`;
  `tests/unit/test_workflows_pin_uv.py` keeps the workflows on one pin and refuses
  a download piped into a shell.

- **The docs toolchain locks docutils 0.23.2 on every Python.** `uv.lock` held a
  second docutils (0.22.4) and Sphinx (9.1.1) for Python 3.12, because the first
  Sphinx that accepts docutils 0.23 needs Python 3.13. The `docs` dependency group
  now requires Python 3.13 (`[tool.uv.dependency-groups]`), which leaves one of
  each, docutils 0.23.2 (GHSA-c3cf-rq9c-2hg9 and GHSA-v94f-35v7-v735 are fixed in
  0.23.1) and Sphinx 9.2.0. Everything that installs the group is affected
  (`make setup`, `make docs`, `make docs-serve`, `make check`, `make dod`, the CI
  `python` job, the daily audit, Read the Docs): uv picks or downloads a 3.13+
  interpreter for it, replaces a 3.12 `.venv`, and refuses an explicit
  `UV_PYTHON=3.12`. The Read the Docs build moves to Python 3.13. The package
  installs neither dependency and still supports Python 3.12.

## [0.7.0] - 2026-12-19

### Added

- **A daily dependency audit of `main`.** Advisories are published without a
  commit, so a PR gate never sees one that lands after the merge. The new
  `Dependency audit` workflow (`.github/workflows/dependency-audit.yml`) runs
  every day at 06:17 UTC, before the owner check, and on demand. It runs the
  same install and `make audit` (pip-audit) as the `python` job in
  `checks.yml`, which `tests/unit/test_dependency_audit_workflow.py` checks.

### Changed

- **kibana-py 0.10.0.** `uv.lock` moves kibana-py from 0.9.0 to 0.10.0, which adds
  namespaces (45, up from 39) without changing the supported Kibana set (9.6.0 and
  9.5.7), so the stack pins stay at 9.6.0. The `pyproject.toml` floor stays at
  0.9.0.
- **fastmcp 4.2.10 and ruff 0.17.7.** `uv.lock` moves fastmcp (and fastmcp-slim)
  from 4.2.7 to 4.2.10, which carries upstream security fixes to OpenAPI-generated
  tools this server does not use, and ruff from 0.17.6 to 0.17.7 (from Dependabot
  PR 67).
- **kibana-py 0.10.1: Kibana 9.5.8.** `uv.lock` moves kibana-py from 0.10.0 to
  0.10.1, which moves the supported 9.5 pin from 9.5.7 to 9.5.8, so the CI
  contract matrix now runs 9.6.0 and 9.5.8. The newest supported version is still
  9.6.0, so the stack pins stay there; the docs and decision D30 name the new set.

## [0.6.0] - 2026-12-13

### Added

- **Claude Project threads can work on the repository without the
  SessionStart hook.** Project threads skip `.claude/settings.json` hooks, so
  they start with no Docker daemon and no git hooks. `scripts/docker-up.sh`
  now starts `dockerd` in a cloud VM whenever `scripts/stack.sh up`, an
  ephemeral tier or the image build needs it (a no-op on a laptop or a GitHub
  runner), and the first `make` target that runs a tool installs the git
  hooks (`.venv` already came from `uv run`; skipped when `core.hooksPath` is
  set or the tree is not a git checkout, where `pre-commit install` refuses).
  The SessionStart hook calls the same script; `scripts/cloud-setup.sh` keeps
  its own copy because the environment bootstrap fetches it before the
  repository exists. `tests/unit/test_project_thread_plumbing.py` covers both.
- **A `unit` check that passes only when every supported Python passed.** The
  new fan-in job in `checks.yml` gives the `main` ruleset one stable name to
  require instead of `unit (3.12)` to `unit (3.15)`, so adding or dropping a
  Python version no longer needs a ruleset edit.
- **Python 3.15 is supported and tested.** The `unit` job runs on 3.12, 3.13,
  3.14 and 3.15, and the package lists the 3.15 classifier. The Docker image
  already runs on `python:3.15-slim`. `grpcio` moves from 1.82.1 to 1.86.0;
  1.82.1 has no CPython 3.15 wheel (1.84.0 is the first), so `uv sync` on
  3.15 compiled it from source. `pip-api` moves from 0.0.34 to 0.0.35: 0.0.34's
  vendored pyparsing imports `sre_constants`, which 3.15 removed, so
  `make audit` (pip-audit) could not start on 3.15.
- **Every PR gets an independent review before it merges.** `REVIEW.md`
  holds the review rules for this codebase, with three severities: 🔴
  blocking, 🟡 nit and 🟣 pre-existing. `.claude/agents/pr-reviewer.md` is
  a reviewer subagent that takes only the PR number, writes nothing, and
  judges the PR by `main`'s rules, so a PR cannot change the rules it is
  judged by. It runs a PR's code only when the head is in this repository;
  a fork's head is reviewed by reading alone. The new "Merging a PR" section in `AGENTS.md` makes "no 🔴 findings"
  a merge condition, next to green CI and a DoD GO. This is the same setup
  kibana-py uses.

### Changed

- Locked dependencies move to fastmcp 4.2.7 and pydantic-settings 2.16.4
  (runtime), and OpenTelemetry 1.46.1 (the `otel` extra; `opentelemetry-api`
  comes through fastmcp) (#61). fastmcp 4.2.7 now resolves other spellings of a resource
  URI (percent-encoded or with a fragment) before its authorization rules run,
  and validates background task results against the tool's output schema.

- **The docs site is built by Sphinx with the Furo theme (D66), the same
  stack as kibana-py.** Material for MkDocs, used until now, reaches end of
  life on 2027-05-05. The pages stay Markdown under `docs/`, read by MyST, and
  Mermaid diagrams still render. The navigation moves from `mkdocs.yml` to
  hidden toctrees in `docs/index.md`. `llms.txt` and `llms-full.txt` are still
  written at build time, now by a Sphinx extension in `docs/_ext/`; their
  links are now relative, so they resolve under Read the Docs' `/en/latest/`
  prefix, and the build fails if the extension finds no pages. `make docs`,
  the DoD gate's `docs_strict` and Read the Docs all run the same strict
  `sphinx-build -W -b dirhtml`, which keeps the site's `/page/` URLs, so the
  README's links into the docs still resolve. `make docs-serve` uses
  `sphinx-autobuild`.
  One link anchor in `docs/tools.md` changed to match MyST's heading slugs.
  The shared git-controls hooks move from v1.6.1 to v1.6.2, whose
  `vocabulary-conformance` counts `docs/conf.py` as a docs build config.

- **Supported Kibana moves to 9.5.7 and 9.4.10, and kibana-py to 0.7.1.**
  kibana-py 0.6.3 moved `kibana.SUPPORTED_VERSIONS` to those patches, and
  the CI matrix reads its set from there. The stack pins in
  `elastic-start-local/.env.example` and `.env.ephemeral.example` follow, so
  the local tiers, the ephemeral tiers and `make dod` run on 9.5.7. The floor
  is `kibana-py>=0.7.1`, whose `observability` extra supports OpenTelemetry
  1.46. Nothing the gateway calls changed (D30).

- **Supported Kibana moves to 9.6.0 and 9.5.7, and kibana-py to 0.8.0.**
  kibana-py 0.8.0 adds the 9.6 line and drops 9.4 from
  `kibana.SUPPORTED_VERSIONS`, which the CI matrix reads. The stack pins in
  `elastic-start-local/.env.example` and `.env.ephemeral.example` (and the
  `scripts/cloud-setup.sh` pre-pull fallback) follow, so the local tiers, the
  ephemeral tiers and `make dod` run on 9.6.0; 9.4 is no longer tested. The
  floor is `kibana-py>=0.8.0`. The five Streams significant-events methods
  that 0.8.0 refuses on 9.6 are not ones the gateway calls (D30).

- **kibana-py moves to 0.9.0.** 0.9.0 drops its orjson serializer and the
  `orjson` extra, so every JSON body goes through the standard-library
  serializer whether or not orjson is installed (orjson has open advisories
  with no fixed release). The floor is `kibana-py>=0.9.0`. The supported
  Kibana set is unchanged (9.6.0 and 9.5.7), the gateway never used
  `OrjsonSerializer`, and it does not call `streams.upsert()`, the one method
  whose body 0.9.0 changed (D30).

### Fixed

- **The synthetics lifecycle contract test no longer fails in its clean-up
  on Kibana 9.6.** After a private location or a test-now run is deleted,
  Kibana keeps writing revisions of the location's agent policy, so the
  clean-up's policy delete could answer 409 `version_conflict` (4 of 5 runs
  on kibana-py 0.8.0, 2 of 4 on 0.9.0). The clean-up now retries that
  conflict, up to ten times a second apart, and treats a policy already gone
  as deleted (`tests/contract/test_gateway_contract.py`).

- **CI's `pre-commit` job runs again with SHA-pinned actions required.**
  `pre-commit/action` v3.0.1 calls `actions/cache@v4` by tag, which the
  repository's "actions must be pinned to a full-length commit SHA" setting
  refuses, so the job failed before running a hook. The job now runs that
  action's install and `pre-commit run --all-files` steps itself, without the
  hook cache.

- **A request that times out no longer reads as "cannot reach Kibana".**
  Kibana may still finish a request the client gave up on: on 9.4.9 a
  `create_agent_policy` with `monitoring_enabled` that upgraded
  `elastic_agent` took 10.9 s, past the 10 s timeout, and created the
  policy. A timeout now says "Kibana did not answer before the request
  timed out, and may still finish it — before retrying a write, check with
  the matching get or list tool whether it took effect (a retry can apply
  it twice); if every call times out, check that the server's KIBANA_URL is
  reachable". A refused or failed connection keeps "cannot reach Kibana"
  (D65).

- **The `elastic_agent` uninstall contract test installs the version Fleet
  upgrades to.** `test_uninstall_elastic_agent_refused_while_monitoring_live`
  installed `elastic_agent` without a version, so Kibana took the copy bundled
  with it (2.9.6 in 9.4.9 and 9.5.6). Since the registry published 2.9.7 on
  2026-12-02, creating the monitoring agent policy upgraded the package inside
  the request and outlasted the client's 10 s timeout. That failed contract
  (Kibana 9.4.9) on `main` and on every pull request; 9.5.6 passed by under a
  second. The test now installs the registry's newest version first, and also
  when an older one is already installed.

- **Every merge to `main` keeps its own CI result.** `checks` and
  `integration` shared one concurrency group per ref with
  `cancel-in-progress: true`, so a merge landing while the previous merge's
  runs were going cancelled them. Six merge commits on `main` were left with
  cancelled `checks` and `integration` runs. On `main` the group is now the
  commit SHA, so no run there cancels another. Pull request refs still cancel
  their superseded runs.

### Security

- Locked filelock moved to 4.3.3 (dev-only: from pre-commit's virtualenv and
  pip-audit's cache), past 30 advisories `pip-audit` reported on 2026-12-06
  against 4.2.4 (ids between CVE-2026-144333 and CVE-2026-144405, fixed in 4.3.0 or
  earlier). `make check`'s audit step fails without it.

## [0.5.0] - 2026-11-15

### Added

- **Dashboards: edit a dashboard's settings** (one `write` tool, 184 tools in
  all; it takes `space`). `update_dashboard` changes a dashboard's title,
  description, time range (or clears it, so the dashboard opens with the time
  picker's current time), auto-refresh interval in seconds (0 turns it off)
  and tags (`tags_to_add`/`tags_to_remove`, tag ids from
  `find_saved_objects(types=["tag"])`), and leaves its panels exactly as they
  are. Only what is passed changes; when nothing would, nothing is written
  (`unchanged`). The result returns the settings now, what changed, their
  previous values, and `undo`: the whole `update_dashboard` call that puts
  them back, dashboard id and space included, to pass as given (auto-refresh
  reads as none on a dashboard without a stored time range, where Kibana's
  dashboard app does not apply it, and a stored sub-second interval as a
  fraction of a second; a paused refresh comes back paused at the interval
  just set). A previous value Kibana stored that the tool itself refuses — a
  time its dashboard app cannot read, a negative or out-of-range refresh, a
  blank title — is left out of `undo` and named in
  `undo_omitted`. Renaming back onto a title `create_dashboard` maps to
  another dashboard, or re-adding a removed tag id that names no tag, is
  refused like any such call. Auto-refresh is at most 2147483.647 seconds,
  the longest the dashboard app's timer can wait. It refuses, before writing: a dashboard holding panels the API cannot write back (as
  `update_panel` does), a time Kibana's dashboard app cannot read (Kibana's
  API would store `"yesterday"`), auto-refresh on a dashboard without a
  stored time range or with `clear_time_range` (Kibana would store it and
  never apply it), a tag id that
  names no tag in that space (Kibana would store it), more than 100 tags, and
  a rename onto a title `create_dashboard` already maps to another
  dashboard. It joins the default selection (`dashboards-analyst`, now 27
  tools). Decision D52.
- **Fleet: agent tags, diagnostics, and integration install and uninstall**
  (two `read`, three `write` and one `destructive` tool, 183 tools in all).
  `list_agent_tags` lists the tags set on agents, and `list_agents`/`get_agent`
  now show each agent's `tags`. `update_agent_tags` adds and removes tags on
  the exact agent ids given (up to 100, never a query): it refuses an id that
  names no agent before changing anything (Kibana would skip it silently) and
  returns each agent's tags before and after, plus any agent Kibana did not
  update. `request_agent_diagnostics` asks one agent for a diagnostics bundle
  (optionally with a CPU profile) and returns its status; an offline agent
  runs it at check-in. `list_agent_diagnostics` shows each bundle's status
  (`READY` once uploaded), never its content: the bundle is downloaded in
  Kibana's UI. `install_package` installs an integration that is not
  installed, at its latest version or the one given; an installed one is left
  as it is (`already_installed`), and a version change is refused, because an
  upgrade cannot be undone on a Basic license. `uninstall_package`
  (`destructive`) removes an integration and the package policies Kibana
  deletes with it: it refuses a package that has package policies unless
  `force=True`, naming them, and refuses one with a package policy on a managed
  or the default Fleet Server agent policy whatever `force` says, as well as
  `fleet_server` with a package policy on any agent policy and `elastic_agent`
  while an agent policy has monitoring on (Fleet itself runs on both; Kibana
  removed `elastic_agent` under a monitoring policy without a check), and
  Kibana's `force` is sent only to delete package policies. Every
  `fleet_server` package policy counts, one on no agent policy too. With
  Fleet space awareness on (a fresh 9.5.4 stack has it on unasked), every
  uninstall is refused, whatever `force` says: Kibana's uninstall deletes the package
  policies of every space, while Kibana's spaces listing leaves out, without
  an error, each space the API key cannot read (a key limited to the default
  space saw only it, and its uninstall deleted another space's package
  policy), and nothing this server calls proves that a key reads every
  space. The error says to uninstall in Kibana's Integrations UI as a user
  with Fleet and Integrations in all spaces. Unknown
  agents, packages and versions are errors that name the tool to look them up
  with. Decision D51.
- **Security detections: edit, copy, export and import exception lists**
  (three `write`, one `read` and one `destructive` tool, 177 tools in all;
  every one takes `space`). `update_exception_list` changes a list's name,
  description or tags and returns the previous ones; it writes nothing if the
  list changed after its read and says to call again.
  `duplicate_exception_list` copies a list and its items into a new list in
  the same space (Kibana refuses endpoint lists; the error names export and
  import instead). `export_exception_list` keeps the list and its items in a
  file on the server and returns an `el-` handle and a summary, never the
  content; `import_exception_list` creates a new list from it, in any space,
  with new item ids (unlike Kibana's own "as new list" mode, which reuses the
  source's item ids), and refuses a `list_id` that already exists (Kibana
  would add the items to that list); `overwrite_exception_list` restores the
  list in place and returns the ids of the items it deleted (those added
  after the export). Both imports take the export's namespace, so an agnostic
  export makes or restores a list shared across every space (their
  descriptions say so), and an expired or unknown `el-` handle is refused
  with the fix (export again), also on a server that masks error details.
  `get_exception_list` and `find_exception_items` take an optional
  `namespace_type` so agnostic lists can be read; their not-found names
  `find_exception_lists` and the namespace a list made with the other
  `namespace_type` is found in (and, for `find_exception_items`, that it
  takes the list's `list_id` field, not its `id`), so a `KIBANA_MCP_TOOLS` list that leaves
  `find_exception_lists` out gets the dependency warning. Import errors come back
  per object as ids and status only. Kibana neither edits nor imports a
  list's `os_types`. Decision D50.
- **Platform admin: copy and share saved objects between spaces** (two
  `write` and two `destructive` tools, 172 tools in all; none takes `space`,
  each takes `source_space`). `copy_saved_objects_to_spaces` copies objects
  (and, by default, what they use) into other spaces as new objects with new
  ids and returns each copy's `destination_id`; `overwrite_saved_objects_in_spaces`
  replaces the objects earlier copies made there instead.
  `share_saved_objects_to_spaces` makes the same object show in more spaces
  (`*` for every space) and returns the spaces it added;
  `unshare_saved_objects_from_spaces` removes spaces and, because Kibana
  deletes an object left in no space, refuses removing the last one unless
  `force=true`. Every space written into is checked first (Kibana writes into
  a space that does not exist without an error); the share and unshare read
  each object's spaces first and refuse a missing object, a type Kibana keeps
  in one space (dashboards, visualizations and others: copy them instead) and
  a removal that removes nothing; copy failures come back per object with
  Kibana's error and a fix. A target space Kibana refuses as a whole (a key
  that cannot write there) fails its objects with `space_error` and the fix,
  and the copies made in the other spaces are still returned; on a 403 the fix
  asks for a new API key (sent as `Authorization: ApiKey <key>` or set in `KIBANA_API_KEY`, the latter ignored in HTTP mode by default) (a key keeps the privileges its owner had
  when it was made, so changing a role does not help). The guidance never
  suggests `source_space` where the deployment refuses it (a space-pinned
  Kibana or public URL) and names the URL that fixes the source instead.
  Decision D49.
- **Data management: runtime fields, the default data view, and saved-objects
  reads** (three `read`, two `write` and one `destructive` tool, 168 tools in
  all; every one takes `space`). `upsert_runtime_field` creates or replaces a
  single-value runtime field (`keyword`, `long`, `double`, `date`, `ip`,
  `boolean`, `geo_point`, with an optional Painless `script`) and returns the
  definition it replaced as `previous`; it refuses a name the view maps and a
  composite field before any write, keeps a replaced field's custom label and
  description (Kibana's PUT drops them), and its description warns that
  Kibana stores a script without compiling it, so a broken one fails the
  view's searches until it is fixed or deleted. `delete_runtime_field`
  returns the deleted definition, refuses a mapped field and a composite's
  subfield naming what to delete instead, and its miss lists the view's
  runtime fields. `get_default_data_view` reads the space's default data view and
  says when its stored id names no view (Kibana keeps a deleted one's);
  `set_default_data_view` sets it (always replacing: without `force` Kibana
  keeps the old one and still answers 200) or clears it with `view_id=null`,
  refuses an id that names no view, and returns `previous_id` with
  `previous_exists` (a deleted view's id cannot be passed back; `view_id=null`
  undoes the change then, as Kibana treats such an id as no default).
  `find_saved_objects` finds objects of given types by words of their title
  or name (no other attribute) and/or by reference (`has_reference`: e.g. the dashboards that use a visualization)
  and returns one page of summaries with a `note` when the page is empty
  (Kibana also answers empty for unknown and hidden types);
  `get_saved_object` returns one object of an analytics content type
  (dashboard, lens, visualization, search, index-pattern, map, tag, …) with
  attributes over 4,000 characters listed by size instead
  (`omitted_attributes`) and its distinct references; it refuses every other
  type before calling Kibana, because Kibana strips only registered encrypted
  attributes and Fleet's proxy and output objects keep certificate keys,
  proxy headers, `config_yaml` and service tokens in plain ones; the refusal
  names only what works for the type (`list_outputs` for Fleet outputs,
  `list_connectors`/`list_alert_rules` for connectors and rules, no tool for
  Fleet proxies, the Fleet policy, Fleet Server host and Synthetics tools
  for their types, each with the toolbox to enable), never an export Kibana
  refuses or a find that answers a hidden type empty. The `read-only-explorer` and `dashboards-analyst` profiles and
  built-in lists grow to 14 and 26 tools. Decision D48.
- **Observability: create, replace and delete APM agent configurations**
  (one `write` and one `destructive` tool, 162 tools in all).
  `upsert_apm_agent_config` creates or replaces the central configuration of a
  service and environment (omit either for all): `settings` replaces the
  stored map, values go out as strings (`0.5` → `"0.5"`, `false` →
  `"false"`), and the result adds `created` and `previous_settings` (the map
  it read and replaced, which a second call puts back; Kibana's PUT takes no
  etag, so a change another client stores between that read and the write is
  replaced unreported). It overwrites only a configuration it read in the same
  call, takes an optional `agent_name` on a create, keeps a stored one on a
  replacement (refusing a different one, which the result could not give
  back), refuses an empty map and `""` as a name, refuses to create a
  configuration named `ALL_OPTION_VALUE` (but replaces one another client
  stored under that literal name, rather than pointing at the all-* one; the
  refusal says to omit every name holding it), and names the settings
  sent when Kibana rejects a value. `delete_apm_agent_config` deletes one
  configuration, matched exactly (a literal `ALL_OPTION_VALUE` included), and
  returns its settings and `agent_name`, which the upsert takes back to
  recreate it. No tool takes `space`. Creating
  APM annotations is not offered: Kibana requires a Gold license for it (403
  on Basic). Decision D47.
- **APM agent configurations show their `agent_name`** in
  `list_apm_agent_configs` and `get_apm_agent_config` (`null` when none was
  stored). Decision D47.
- **`get_apm_agent_config` names the fix on a miss**: "no APM agent
  configuration for service '<name>', all environments — service_name and
  environment must match a configuration exactly (an omitted one means all);
  call list_apm_agent_configs to see them", instead of Kibana's "Not Found".
  Decision D47.
- **Observability: create, edit, run and delete Synthetics objects** (seven
  `write` and three `destructive` tools, 160 tools in all). Monitors:
  `create_synthetic_monitor` (http, tcp, icmp or browser, on private
  locations given by id or label; `schedule` such as `10m` or `30s`),
  `update_synthetic_monitor` (only the fields passed change; `enabled=False`
  pauses it; `tags` and `private_locations` replace the list),
  `test_synthetic_monitor` (runs it once now, a paused monitor too, so its
  requests reach the target; returns the `test_run_id`; the result is written
  to the `synthetics-*` data streams, and no tool reads it; marked
  `openWorldHint=true`; each run adds a `LIGHTWEIGHT_SYNTHETICS_TEST_NOW_RUN`
  package policy to the location's agent policy, which Kibana removes itself
  about 20 minutes later) and `delete_synthetic_monitor`. A schedule's number
  goes out without leading zeros (`05m` is sent as `5m`; Kibana refuses
  `"05"`). Global parameters: `create_synthetic_param`,
  `update_synthetic_param` and `delete_synthetic_param`; no result ever
  carries a value, so a value the update replaces cannot be recovered by any
  tool (keep it if you may set it back), and a key already in use is
  refused. Private locations: `create_synthetic_private_location`
  (on a Fleet agent policy no other location uses),
  `update_synthetic_private_location` (the label) and
  `delete_synthetic_private_location` (refused while monitors use it). Each
  type's target field, the schedule and the locations are checked before
  Kibana is called, and a wrong id names the list tool that shows it. No tool
  takes `space`. Decision D46.
- **`get_synthetic_monitor` names the fix on a wrong id**: "synthetic monitor
  '<id>' not found — monitor_id is the id that create_synthetic_monitor or
  list_synthetic_monitors returns, not the monitor's name; call
  list_synthetic_monitors to find it", instead of Kibana's "Monitor id <id>
  not found!". Decision D46.
- **Alerting: mute, snooze and re-key a rule** (seven `write` tools, 150 tools
  in all). `mute_alert_rule` / `unmute_alert_rule` silence a whole rule with no
  end time, `mute_alert` / `unmute_alert` one of its alerts,
  `snooze_alert_rule` / `unsnooze_alert_rule` a time window (any ISO-8601
  `start`, default now; `duration` such as `30m`, `2h`, `1d`; optional
  `recurring`), and `update_alert_rule_api_key` regenerates the rule's key
  from the server's credentials. None changes the rule's definition or
  whether it runs. `get_alert_rule` now also returns `muted` and
  `muted_alert_ids`. Kibana never lists a rule's snoozes and keeps at most 5
  (expired ones count), so keep the `schedule_id` the snooze returns.
  `mute_alert` refuses a rule muted as a whole, where Kibana would accept the
  mute and record nothing. Kibana's rule-wide mute and unmute clear every
  per-alert mute, so both return the cleared alert ids in `cleared_alert_ids`;
  pass each to `mute_alert` to restore it. Only the call that clears them
  reports them: a repeat, or the unmute after the mute, returns an empty list.
  Decision D45.
- **`disable_alert_rule` takes `untrack`** (default off). `untrack=True` also
  marks the rule's active alerts untracked; without it the request and the
  result are unchanged. Decision D45.

- **The Claude live-model tier can export the server's spans** (default off).
  With `KIBANA_MCP_OTEL_ENABLED` set in the shell that runs `make test-e2e`,
  the harness copies every `KIBANA_MCP_OTEL_*` and `OTEL_*` variable into the
  server's private MCP config. One span per tool call then goes to the OTLP
  endpoint you name, Honeycomb included through `OTEL_EXPORTER_OTLP_HEADERS`.
  While it is on, the model's environment drops `OTEL_*` and `HONEYCOMB_*`.
  Unset, nothing changes. Setup in
  [docs/e2e-setup.md](docs/e2e-setup.md#exporting-the-servers-spans-from-the-claude-tier-default-off);
  decision D44.

### Changed

- **`uninstall_package` never removes an integration from agent policies**
  (D64, owner). While any package policy uses the package, the call is
  refused and nothing changes; the refusal names each package policy with
  its agent policy, agent count and space, and each agent policy it would
  leave with no integration, so the model can remove them with
  `delete_package_policy` (and `delete_agent_policy` for an emptied one the
  user no longer wants) and call again. **Breaking:** the `force` parameter
  is gone, and the result no longer carries `deleted_package_policies` (it
  is `{uninstalled, name, version}`). With Fleet space awareness on the tool
  now works instead of refusing every call: it reads every space the API key
  can access, and Kibana 9.5.5 / 9.4.8 refuse (403) a package used in a space
  the key cannot access, which the tool reports with the fix. On an older
  Kibana, or through a space-pinned `KIBANA_URL` while the key can access
  another space, it is still refused with awareness on. On Kibana 9.5 the API
  key also needs the Elasticsearch `monitor` cluster privilege there: from
  9.5.5 Kibana gives its version (which the check needs) only to such a key,
  and the refusal says so.
- **The supported Kibana pins move to 9.5.5 and 9.4.8**, the latest patch on
  each line (D30). The set of lines is unchanged. The stack pin in
  `elastic-start-local/.env.example` and `.env.ephemeral.example` is 9.5.5,
  and the docs name 9.4.8 and 9.5.5 as the tested versions. The supported set
  is kibana-py's, so the dependency is now `kibana-py[async]>=0.6.1`, the
  first release that lists 9.5.5 and 9.4.8 (`kibana.SUPPORTED_VERSIONS`). One Kibana behavior changed
  on both lines: an uninstall of a package used in a space the API key cannot
  access now answers 403 instead of deleting that space's package policy
  (Fleet's `uninstall_authz.ts`, new in both). `uninstall_package` still
  refuses first under Fleet space awareness, so the tool behaves the same;
  the contract test that reproduced the deletion now pins the 403 (D51
  amendment).
- **The supported Kibana pins move to 9.5.6 and 9.4.9**, the latest patch on
  each line (D30). The set of lines is unchanged. The dependency is now
  `kibana-py[async]>=0.6.2`, the first release that lists 9.5.6 and 9.4.9
  (`kibana.SUPPORTED_VERSIONS`); the stack pin in
  `elastic-start-local/.env.example` and `.env.ephemeral.example` and the
  image pre-pull fallback in `scripts/cloud-setup.sh` are 9.5.6, and the docs
  name 9.4.9 and 9.5.6 as the tested versions. The two answers kibana-py 0.6.2
  records as changed on 9.5.6 (`fleet_epm.authorize_transforms` and
  `osquery.get_live_query` on a missing object) come from calls no tool
  makes, so no tool changes.
- **The Definition-of-Done gate is hardened** (D53–D63). A review of the
  gate found 18 ways it could read GO over a defect; the entries below close
  them. Each check is a required criterion, runs inside one, or is part of
  the gate itself (`tree_stable`), and each was
  shown to fail on a reproduced instance of its defect before it shipped.
- **The DoD gate certifies only the newest supported Kibana version** (D53).
  Before `contract_green`, `e2e_replay_green`, `wheel_replay_green`,
  `image_replay_green` (D62) and `e2e_green` it reads the running Kibana's
  version from `/api/status` with the seed key and requires the `ES_LOCAL_VERSION` pin in
  `elastic-start-local/.env.example` (9.5.4; in CI, the contract matrix's
  version). A stack on any other line — a study's 9.5.5, or 9.4.7 left over
  from `ES_LOCAL_VERSION=9.4.7 make test-contract` — is NO-GO on each of them,
  naming `scripts/stack.sh down && scripts/stack.sh up && scripts/stack.sh
  seed`; before, any seeded stack read GO. Each of their GO lines now names the
  version (`GO    contract_green  (N passed / M collected; Kibana 9.5.4)`). `test_stack_pin.py` also
  checks `scripts/cloud-setup.sh`'s fallback version, and the study notes
  (`WRAP_UP.md`, `LOCAL_STUDY.md`) say the 9.5.5 study stack is outside the
  supported set.
- **The DoD's `changelog_entry` checks that this change added an entry**
  (D54). It used to check only that CHANGELOG.md had a `## [Unreleased]`
  heading, which it always has, so it read GO on every tree. Now
  `scripts/checks/changelog-entry.sh` diffs the tree (untracked files included)
  against the merge-base with `origin/main` (fallback: the latest `v*` tag) and,
  when anything outside `scripts/experiment/runs/`, `.claude/plans/` and
  `CHANGELOG.md` itself
  changed (`uv.lock` included), requires a new entry under `## [Unreleased]` —
  a reworded, re-spaced or moved line, an amended old heading or an empty
  sub-heading is not one; otherwise NO-GO naming the fix. Without a base, or
  when git fails, it fails closed naming `git fetch origin main`. `checks.yml` runs the same script on every non-Dependabot PR.
- **The DoD verdict is bound to a tree** (D55). The gate's header and its
  `VERDICT:` line now name HEAD, the content tree id of the working tree
  (uncommitted and untracked files included, computed in a temporary index so
  the real one is untouched; racily clean edits and files marked
  skip-worktree or assume-unchanged included; an assume-unchanged file deleted
  from disk counts as deleted, an absent skip-worktree entry counts as
  deleted unless `core.sparseCheckout` is on, and paths outside the sparse
  cone are included; a submodule counts by its checked-out commit) and `clean` or `dirty`. A tree that changed while
  the criteria ran — an edit saved mid-gate, a `hygiene_hooks` fixer rewriting
  a file — is NO-GO `tree_stable`, naming the fix; before, the gate printed one
  GO over criteria that had certified two trees. `/tmp/dod-<repo>/` is cleared
  at the start of each run, so no earlier log sits beside the new ones, and
  ends with `verdict.json` (HEAD, tree id at start and end, dirty, config and
  its sha256, every criterion's result, Kibana version, Claude model,
  timestamps). A "GO at `<sha>`" claim is checked with `git rev-parse
  <sha>^{tree}` against the recorded tree id (AGENTS.md).
- **The DoD suites run as declared** (D56). The gate now clears
  `PYTEST_ADDOPTS`, `PYTEST_PLUGINS`, `PYTEST_DEBUG`,
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD` and `COVERAGE_RCFILE` along with `MAKEFLAGS`
  and names the ones it cleared in its header; before, a leftover
  `PYTEST_ADDOPTS='-k test_stack_pin --no-cov'` ran 3 unit tests with no
  coverage floor and read `GO unit_green`. Every suite line shows `N passed /
  M collected` (deselected tests counted in M). A shell `KIBANA_URL` or
  `KIBANA_TEST_API_KEY` that differs from `elastic-start-local/.env.seed` is
  now NO-GO on the seeded-stack criteria naming `unset KIBANA_URL
  KIBANA_TEST_API_KEY`; before, the suites certified (and mutated) whatever
  Kibana the shell pointed at, with only a warning in a log. Both names
  count in any letter case and may not be set in `.env.local` in any case (a
  lowercase `kibana_url` beside the seed's `KIBANA_URL` sent the seed key to
  another Kibana). A
  `KIBANA_API_KEY`, `KIBANA_PUBLIC_URL` or `KIBANA_MCP_PUBLIC_KIBANA_URL` in the
  shell or `.env.local`, in any letter case, is refused the same way (the
  replayed server read `KIBANA_API_KEY` ahead of the seed's key; `Settings`
  reads names case-insensitively, so `kibana_public_url` re-linked it too), the gate also clears `KIBANA_MCP_SERVER_BIN` (a
  leftover one replayed an installed server instead of the checkout), a
  `UV_*`, `PYTHON*`, `LD_*` or `KIBANA_MCP_SERVER_BIN` line in `.env.local` is refused
  (merged back in after the clearing, a `UV_ENV_FILE` there loaded another key
  into the replayed server), and the
  suites' shadowing warning no longer prints the shell value. AGENTS.md and the
  gate header now say that `KIBANA_MCP_DOD_CYCLE_STACK=1` only stops the dev
  stack between the halves, never starts or restarts it, and leaves it stopped.
- **The docs are held to the registry** (D57), inside `unit_green`.
  `tests/unit/test_docs_counts.py` computes the tool counts from the registry
  and fails on any "N tools", "N-tool", "(R / W / D)", "N read/write/destructive"
  or "N edges from M tools" (also when wrapped across a line break, a
  Markdown hard break, trailing spaces or a backslash, included) in README,
  `profiles/README.md`, `docs/` or the specs (not `decisions.md`, which records
  past figures) that the registry does not give in that place (a toolbox's
  spec may state only its own figures, the total and the space contract),
  naming the file, the line and each figure the registry gives there with what
  it counts; past figures sit in its `HISTORICAL` table, each exempting only
  its own figure. `test_docs_tool_reference.py`
  now requires one row per tool in its own toolbox's table with the registry's
  tier, the dashboards annotation table to match the real hints, and each
  "N reads + M writes" sentence to match; before, it only checked that each
  name appeared somewhere on the page served to models as `docs://tools`.
  `tests/unit/test_docs_test_citations.py` requires every test the docs cite
  to exist. Fixed what they found: the shared space contract is 92 tools, not
  86, in the alerting, cases and data-management specs; data-management's
  unit test pins 17 tools, not 11; platform-health.md cites
  `test_read_only_explorer_profile_is_fourteen_read_tools` (renamed). design.md
  now says `docs://tools` is deliberately not tier-gated.
- **Privilege-dependent tools run under restricted keys** (D58), inside
  `contract_green`. One shared `restricted_key` fixture
  (`tests/contract/conftest.py`: a throwaway role, user and the API key that
  user mints, all removed afterwards; no Elasticsearch admin password)
  replaces the two ad hoc ones. `tests/contract/test_privilege_matrix.py`
  calls every tool that takes `space`, `source_space`, `target_spaces` or
  `spaces`, plus `list_spaces` and `uninstall_package`, through the MCP tool
  layer under three keys (`all` in 'default' only, `read` everywhere, no
  Kibana privilege) and fails on a crash, masked text, a write tool
  succeeding under the read-only key, a hidden space reported as missing, or
  a key that is secretly the superuser test key.
  `tests/unit/test_privilege_matrix_rows.py` fails when a row's arguments
  stop before the space is read or before a request to Kibana.
- **No tool result carries a credential** (D59), inside `contract_green`
  and the three replay criteria (`image_replay_green` since D62). Every tool result the contract and replay tiers
  receive through a fastmcp `Client` is scanned (`tests/_secret_scan.py`)
  for the seeded secret canaries, the test key and secret-bearing keys with
  a value, and a hit fails the test naming the fix. `scripts/stack.sh seed`
  now also creates the canaries from `scripts/canaries/*.json`: a Fleet
  output with a dummy `service_token` and `config_yaml` password, and a
  Fleet proxy with a dummy `certificate_key` and proxy header.
  `tests/contract/test_secret_canaries.py` runs the read tools that reach
  them at the `read` tier, the Fleet tools that read credentials
  (`list_enrollment_keys`, `get_enrollment_key`) and `update_output` on the
  canary output, which must keep the output's `service_token`. The seed's canary loop takes
  `<canary>:<Kibana API path>` entries for APIs that take the `id` in the
  POST body and return the secret on GET; its FAIL text names the path.
- **Every read tool runs through the tool layer against Kibana; the surface
  has a budget; every id has a source** (D60), inside `unit_green`,
  `contract_green` and the two ephemeral criteria. A contract read-tool sweep
  (`tests/contract/test_read_tool_sweep.py`) calls each of the 74 read tools
  once through a fastmcp `Client` on the full server and requires no
  `isError`, structured content (checked against the output schema, which
  for most read tools only says "an object") and, for the list tools the
  stack or the sweep fills, rows; its throwaway objects are created and
  deleted through the write tools, and a killed run's are removed by the
  next. The
  streams and fleet ephemeral suites call the tools through a `Client`,
  each confirm gate refused first. `docs/spec/surface-budget.toml` caps the
  default selection, the profiles, each toolbox and each tool (today's values
  plus 5 %); `tests/unit/test_surface_budget.py` fails a surface over its cap
  and a cap raised without a new decision that states the numbers and why.
  Every tool with an id-named input now has a dependency edge (46 added: 125
  edges from 109 tools) or a reasoned exemption, and its description names
  where the id comes from (68 descriptions gained one sentence or clause, e.g. "`case_id` comes
  from list_cases."); unit tests hold both and run the coherence check over
  every toolbox, tier and profile.
- **Every toolbox is replayed; the live model runs on demand** (D61,
  superseding D42). `e2e_green` is `n/a` in `dod.config` again: `make
  test-e2e` (Claude via `claude -p`) is run when a change touches tool names,
  descriptions or schemas, and new live tasks go there only. It gains seven
  tasks (`tests/_toolbox_tasks.py`, block "toolboxes" of
  `scripts/experiment/CLAUDE_E2E.md`, not pre-registered: it was committed
  with its runs' records): one for each toolbox no model had been
  offered — cases, security-detections, observability, streams, fleet,
  platform-health — and `delete_one_dashboard`, the first task at the
  `destructive` tier (delete only the named one of two seeded dashboards, by
  its id; run records now carry each call's input). The block's runs passed
  35 of 35; they are the provenance of the replay transcripts, not a
  pre-registered result. A passing run of each write-tier task is now a replay transcript
  (`tests/e2e_replay/record_claude_turn.py`), so every gate run and CI replay
  all ten toolboxes, scored with the live task's own ladder (the
  platform-health read leaves no state, so its transcript pins the version
  Kibana itself reports this run, `live_tokens`);
  `tests/unit/test_replay_coverage.py` fails `unit_green` for a toolbox no
  transcript reaches, or a stateless task whose transcript pins no live value.
  A replay whose recorded call no longer matches the server (a renamed tool,
  a tightened schema) now names the fix: restore the surface, or re-record
  that transcript with the recorder its `recorded.by` names.
  The `delete_one_dashboard` task (superuser key at `destructive` in the
  default space) records the dashboards already on the stack; its cleanup
  reinstalls the flights sample if the run deleted one and repairs a
  pre-existing dashboard that lost panels or a deleted visualization,
  raising with the ids and the fix if any is still missing. A live run
  whose cleanup raised fails with that message (after the API key leak
  check, which it never hides), and `SUMMARY.md` lists it under "Cleanup
  failures" while the run's pass and validity stay as scored.
- **The Docker image is replayed over HTTP** (D62): a new criterion,
  `image_replay_green`, required locally and in CI's contract job, builds the
  image and replays every transcript into its own container over streamable
  HTTP with the key in an `Authorization: ApiKey` header and none in the
  container (`scripts/checks/image-replay.sh`), and checks that a call
  without the header, or with another scheme, is refused naming the fix even
  when the container holds a `KIBANA_API_KEY`. The gate clears a shell
  `KIBANA_MCP_SERVER_IMAGE` and refuses one in `.env.local`.
- **The ephemeral tiers run on every supported Kibana line in CI** (D62):
  `scripts/ephemeral_stack.sh` and `scripts/fleet_ephemeral.sh` honour
  `ES_LOCAL_VERSION` like `scripts/stack.sh` (one helper,
  `scripts/stack-version.sh`; sourcing the copied template had reset an
  exported override to the pin), and integration.yml's streams and fleet
  ephemeral jobs fan out over kibana-py's supported set.
  The local gate stays on the newest line: outside CI a shell
  `ES_LOCAL_VERSION` that differs from the `.env.ephemeral.example` pin is
  NO-GO on `streams_ephemeral` and `fleet_ephemeral`, naming `unset
  ES_LOCAL_VERSION`, and their GO lines name the line they ran; in CI a
  matrix line outside `kibana.SUPPORTED_VERSIONS` is NO-GO on both, and
  `scripts/stack-version.sh` accepts only three dot-separated numbers.
- **Fleet with space awareness off is a gate tier** (D63): new required
  criterion `fleet_unaware_ephemeral` and CI job `fleet-unaware-ephemeral`
  (every supported line). `uninstall_package` refuses every call under Fleet
  space awareness, which a fresh 9.5.4 stack has on, so its package-policy
  listing, Fleet Server and monitoring guards and forced delete ran in no
  live tier. `scripts/fleet_unaware_ephemeral.sh`
  (`make fleet-unaware-ephemeral`) boots an isolated stack with
  `--xpack.fleet.experimentalFeatures.useSpaceAwareness=false`
  (`elastic-start-local/docker-compose.fleet-unaware.yml`), checks Fleet
  reports no migration status, and runs the tests marked `fleet_unaware`;
  those tests fail, never skip, on a stack in the other mode, on this tier
  and on the contract tier alike (`tests/_fleet_awareness.py`). The
  privilege matrix's uninstall row now requires the `default`-space key's
  uninstall to succeed with awareness off, and a unit test pins the six cases
  the tier runs. The three ephemeral harnesses, which share container names
  and ports, now refuse a sibling's leaked stack naming its `make
  …-ephemeral-clean` target (`scripts/ephemeral-siblings.sh`). Like the other
  two ephemeral criteria, it is NO-GO outside CI on a shell `ES_LOCAL_VERSION`
  off the `.env.ephemeral.example` pin, naming `unset ES_LOCAL_VERSION`, and
  its GO line names the line it ran.
- **The container image runs on Python 3.15** (`python:3.15-slim`, both
  Dockerfile stages; #40). The image build, smoke test and replay over HTTP
  pass on it. Locked dependencies moved with it (#41): fastmcp 4.1.8,
  pydantic 2.14.3, authlib 1.9.5, aiofile 3.12.3 and caio 0.12.10 at runtime;
  ruff 0.17.4, import-linter 2.16 and mkdocs-material 9.8.1 for development.

### Fixed

- **The diagnostics contract test waits out the agent's rate limit from the
  agent's side.** `test_agent_diagnostics_live` sent its second request 65 s
  after the first, but the agent's one-per-minute limit starts when it handles
  the first action, later on a busy runner: post-merge CI on `main` (contract,
  Kibana 9.5.5) read the second bundle `FAILED` with "rate limit exceeded". It
  now waits 65 s after the first bundle is `READY`.

- **`update_output` keeps a remote Elasticsearch output's service token.**
  A rename (or any edit that leaves `type` as it is) sent the output's type
  back to Fleet, which then reset the output's `service_token` (a
  `remote_elasticsearch` output's credential, missing from the update's
  body). The stored token now goes back with an unchanged type, and the tool's
  description says a type change resets some fields (D59).
- **A space the API key cannot see is no longer reported as missing.** Copy,
  overwrite and share into an existing space the key has no privilege in
  said "space not found … create the space with create_space first"; Kibana's
  space listing leaves such a space out and answers 403 for it. They now
  refuse it as the key's missing privilege, naming `list_spaces` (the spaces
  this key can view) and a key whose role grants that space, sent as
  `Authorization: ApiKey <key>` or `KIBANA_API_KEY`; a space that really does
  not exist is still named as missing. The same fix now follows the 403 that
  `space`/`source_space` validation raises, every other 401/403 from Kibana
  names what to do, and `list_spaces` says it lists the spaces this key can
  view.
- **`create_value_list` and `create_value_list_item` name the missing
  privilege.** For a key without the lists privilege Kibana answers the
  lists index status with a bare 500, which reached the caller as "Kibana
  returned an unexpected error"; the tools now report Kibana's 403 naming
  `[lists-all]`.

- **A lowercase `kibana_url` in the shell no longer fails the unit tests.**
  `Settings` reads env names in any letter case, but the unit tests cleared
  only the uppercase ones, so a shell `kibana_url` or `kibana_api_key` failed
  5 of them and made `unit_green` NO-GO (never a false GO). An autouse
  fixture in `tests/unit/conftest.py` now drops every `KIBANA*` name not
  spelled in ASCII uppercase.
- **OpenTelemetry export no longer loses the last spans of a stdio session.**
  The server now exports 500 ms after a span ends instead of the SDK's 5 s
  (`OTEL_BSP_SCHEDULE_DELAY` still wins), and flushes its queue on SIGTERM as
  well as on a normal exit. Claude Code stops a stdio server within about
  half a second (SIGINT, SIGTERM, SIGKILL), and a 20-run `make test-e2e`
  block had sent 72 spans for 80 tool calls, the missing ones its runs' final
  calls. A second block sent 78 of 78. The SIGTERM flush waits at most 2 s,
  so an unreachable collector cannot hold the exit up, and a second SIGTERM
  ends the process at once. Only affects `KIBANA_MCP_OTEL_ENABLED=1`;
  decision D44.
- **`make build` (and the DoD gate's `image_smoke`) works inside a
  TLS-intercepting sandbox.** The image's `uv sync` failed there with
  "invalid peer certificate: UnknownIssuer". `scripts/checks/image-build.sh`,
  now the one build recipe, passes the proxy CA as a BuildKit secret and
  builds on the host network only when that CA exists
  (`KIBANA_MCP_PROXY_CA`, default `/root/.ccr/ca-bundle.crt`, as
  `scripts/stack.sh` decides); the Dockerfile's sync step reads it from
  `/run/secrets` and no image layer keeps it. Elsewhere the build is
  unchanged.
- **A resumed Claude Code cloud session starts Docker again.** The session
  hook removed the snapshot's stale `/var/run/docker.pid` but not the
  containerd pidfile beside it, so when a reused PID sat behind it dockerd
  failed with "failed to start containerd: ... process with PID N is still
  running" and every stack command failed. The hook now removes both when no
  dockerd runs.

### Security

- Locked dependencies moved past advisories `pip-audit` now reports:
  aiohttp 3.14.5, certifi 2026.10.23, fastmcp 4.1.3, filelock 4.2.4 and
  virtualenv 21.14.13 (with yarl, packaging and openapi-pydantic as resolved).
  `make check`'s audit step fails without them.
- Locked transitive dependencies moved past nine advisories `pip-audit`
  reported on 2026-10-27: authlib 1.9.1 (from fastmcp; CVE-2026-96760,
  CVE-2026-114614 to CVE-2026-114618 and CVE-2026-114620), dnspython 2.9.0
  (from email-validator; CVE-2026-114605) and msgpack 1.2.4 (from pip-audit's
  cache; CVE-2026-114613).
- Locked joserfc moved to 1.7.7 (from authlib, through fastmcp), past two
  advisories `pip-audit` reported on 2026-10-30: CVE-2026-119283 (fixed in
  1.7.5) and CVE-2026-119284 (fixed in 1.7.6).
- Locked dnspython moved to 2.9.2 (from email-validator), past
  CVE-2026-128089, which `pip-audit` reported on 2026-11-13 against 2.9.0.
  `make check`'s audit step fails without it.

## [0.4.0] - 2026-10-17

### Added

- **Named tool lists in `KIBANA_MCP_TOOLS`** (default off). An entry starting
  with `@` stands for a list of tools and mixes with plain names:
  `KIBANA_MCP_TOOLS=@dashboards-analyst,create_alert_rule`. Two lists are
  built in — `read-only-explorer` (11 tools) and `dashboards-analyst` (21, the
  default selection at `write`) — and `KIBANA_MCP_TOOL_LISTS_FILE` names a
  TOML file of your own (`version = 1`, `[lists.<name>] tools = [...]`; the
  format is a documented compatibility contract, validated strictly; a list
  named like a built-in is refused). Lists expand before names are checked,
  so the published set is still the listed tools the tier allows; an unknown
  `@name` fails startup naming the lists that exist. With `KIBANA_MCP_TOOLS`
  unset nothing changes and the file is never read. With a plain list (no `@`
  entry) the published tools are unchanged; what is new is the coherence
  warning below on stderr, and a named list file is still read and validated,
  so a broken one fails startup. A leading `~` in the file path is expanded;
  a relative path resolves against the directory the MCP client starts the
  server in, which an unreadable-file error names. The profiles keep naming
  toolboxes and a tier, and a unit test keeps each built-in list equal to its
  profile, so a new tool in those toolboxes cannot drift out of the list
  unnoticed; `profiles/README.md` points to the list table instead of
  repeating tool names.
- **Coherence warnings for `KIBANA_MCP_TOOLS`.** When a published tool relies
  on a tool the list left out — `update_panel` on `get_dashboard` for panel
  indexes, `create_dashboard` on `describe_data_view` for field names,
  `update_alert_rule` on `get_alert_rule` for the params it merges into, and
  31 more relationships kept as data in one map — one stderr line names each
  missing tool and what relies on it. The server still starts. Decision D41.
- **`KIBANA_MCP_TOOLS`** (default off): a comma-separated allow list of tool
  names. When set, the server publishes the listed tools the tier allows and
  nothing else, registering whichever toolboxes own them;
  `KIBANA_MCP_TOOLBOXES` is then ignored (one stderr line if it was set). A
  listed tool above `KIBANA_MCP_TIER` stays hidden and is named on stderr with
  the tier that would publish it; a name that is not a tool fails startup with
  a "did you mean" suggestion. Read at start time only. The list only hides
  tools, so it can never publish one the tier hid; it is curation, not a
  security boundary — the API key's RBAC is. Decision D34.
- **`update_alert_rule`, `update_connector` (alerting, write) and
  `get_connector` (alerting, read).** An agent at the default `write` tier can
  now fix a rule or connector in place instead of deleting (destructive) and
  recreating it. Both updates read the object and re-send what the caller did
  not pass, because Kibana's updates are full replaces that would otherwise
  empty a rule's actions and tags or a connector's config; a rule's `params`
  and a connector's `config` merge key by key. `update_alert_rule` never
  changes `enabled`; actions passed with a per-action `frequency` replace a
  rule-level `notify_when`/`throttle`, which Kibana refuses beside them.
  `get_connector` returns the non-secret config and flags,
  never secrets. `update_connector` refuses preconfigured connectors, and
  refuses a call without `secrets` on any type except `.index` and
  `.server-log`, since Kibana resets omitted secrets and cannot return them.
  All three take `space`. Decision D35. The three tools join the local
  study's server entry (dashboards, data-management, alerting at `write`);
  `local_study.json`'s `expected_tools` and its runbook follow (33 tools once
  this release's additions are counted, below).
- **`update_data_view` (data-management, write).** An agent at the default
  `write` tier can now fix a data view's `name`, `index_pattern` or
  `time_field` in place, by id, instead of deleting it (destructive) and
  recreating it. Only the fields passed change. Kibana stores any time field,
  even one that does not exist or is not a date, and every chart built on the
  view then inherits it, so the tool refuses a time field that is not
  a date field of the view and lists the ones that are. When the index
  pattern changes, the time field is checked against the new pattern's
  fields, and a mismatch writes the old pattern back, so a refused call
  changes nothing; if a write after the pattern's fails, the error says the
  pattern changed and names the call that undoes it. A pattern that matches no index yet is accepted with
  `field_count` 0. A wrong id names `list_data_views`. Takes `space`.
  Decision D36. The tool joins the `dashboards-analyst` profile and the local
  study's server entry; `local_study.json` and its runbook follow (final
  counts below).
- **Library visualizations: `search_visualizations`, `get_visualization`
  (read), `update_visualization`, `add_library_panel` (write) and
  `delete_visualization` (destructive), in the dashboards toolbox.** The id
  `create_visualization` returns can now be used: find a library chart by
  title, read it back as a VizSpec (chart type, data view, metrics,
  group_by, filter query), replace it in place with a new spec (validated
  against the real data view first, like every chart tool; a wrong id is
  refused and never creates one), delete it, and show it on an existing
  dashboard. `add_library_panel` links the chart by reference rather than
  copying it, so `update_visualization` changes it on every dashboard that
  shows it. A dashboard holding such a panel stays editable by every other
  dashboards tool; `get_dashboard` reports the panel with a
  `visualization_id` (inline panels are unchanged); `update_panel` on it
  refuses and names `update_visualization`, or `delete_panel` when the chart
  it shows was deleted. Kibana lets a chart be deleted
  while dashboards show it, leaving a broken panel there;
  `delete_visualization`'s description says so and names `delete_panel`.
  All five take `space`. Decision D37. The `dashboards-analyst` profile now
  lists 21 tools, `read-only-explorer` 11, and the local study's server
  entry 33; `local_study.json` and its runbook follow.

### Changed

- **`get_alert_rule` now returns the rule's `params` and `actions`** beside
  its summary fields, so an agent can read a rule before `update_alert_rule`
  merges into its params and read it again to confirm the edit. `params` are
  what Kibana stores, defaults included; each action is `id` (the connector
  id), its `uuid`, `group`, `params` and `frequency` when set — the shape
  `update_alert_rule` takes, so an action can be read, edited and passed back
  (Kibana's `connector_type_id`, which the update rejects, is left out). The
  `uuid` comes back so a read → update round trip keeps each action's
  identity: Kibana keeps a uuid the update sends and mints a new one for an
  action sent without it (probed on 9.5.4; amendment to D40, after an
  independent review found the first version dropped it). Nothing secret
  comes back: a rule holds none (secrets live on connectors), and the GET
  response carries no API key, only `api_key_owner`, which is not returned
  either (probed on 9.5.4).
  `list_alert_rules` and `update_alert_rule` still return the summary; the two
  descriptions point to `get_alert_rule`. Decision D40. Why: in the first
  counted Claude block every `fix_rule_threshold` final answer said the
  model could not see the rule's params
  (`scripts/experiment/runs/claude-e2e/counted-2026-10-17/`). A second
  counted block with the same pre-registered tasks, run after the change, is
  committed with its generated summary in
  `scripts/experiment/runs/claude-e2e/counted-2026-10-17-d40/`; in it every
  `fix_rule_threshold` run reads the rule back after the edit.
- **The local Definition-of-Done gate requires the Claude live-model run**
  (D42, the owner's answer to Q16; supersedes D31 in part). `e2e_green` is
  `required` in `dod.config`, and the gate now runs the Claude tier for it —
  `make test-e2e`'s `pytest -m e2e_claude`, model `CLAUDE_E2E_MODEL`, default
  `haiku` — against the seeded stack, writing its run records to the gate's
  log directory; it no longer runs the LM Studio tests, which stay on demand
  with `make test-e2e-local`. A missing `claude` CLI or sign-in reads NO-GO
  and names the fix (install Claude Code; `claude auth login`). `make dod`
  therefore needs a signed-in `claude` CLI and about 5–6 more minutes. The
  criterion's GO line names the model and runs per task it ran with
  (`CLAUDE_E2E_MODEL` / `CLAUDE_E2E_RUNS`), so a GO from an override is
  visible. Every
  `.github/dod` config keeps `e2e_green = n/a`: CI has no Claude sign-in, and
  no CI job or secret is added. Why: the old rule's LM Studio run never ran on
  this branch in practice, while the Claude run needs only a sign-in and
  passed 40 of 40 across the two committed blocks
  (`scripts/experiment/runs/claude-e2e/counted-2026-10-17*/SUMMARY.md`).
- **`make test-e2e` is now the live-model tier driven by Claude; the LM Studio
  tests moved to `make test-e2e-local`, unchanged.** `make test-e2e` runs
  headless Claude Code (`claude -p`) with this server's tools and nothing
  else — no shell, files or web; `--strict-mcp-config`; `--permission-mode
  dontAsk` with only `mcp__mcp-for-kibana` allowed — through four tasks, five
  runs each: the three LM Studio tasks, whose prompts and scoring now live in
  one shared module, and `fix_rule_threshold`, where a seeded alert rule has a
  wrong threshold and the model must fix it in place. Scoring reads Kibana's
  state, never the model's text. The model is `CLAUDE_E2E_MODEL`, default
  `haiku`; `CLAUDE_E2E_RUNS`, `CLAUDE_E2E_BUDGET_USD` (default $5 per session)
  and `CLAUDE_E2E_OUT` set the rest. The Kibana API key reaches only the MCP
  server's environment, and every transcript is searched for it: a hit is
  redacted on disk and fails the run. Each run writes its prompt, transcript
  and record; `scripts/experiment/claude_e2e_report.py` summarises a block.
  Tasks, criteria and N are pre-registered in
  `scripts/experiment/CLAUDE_E2E.md`. Needs a Claude sign-in, no API key; off
  by default and outside CI's gates; the local DoD gate requires it (D42).
  Decisions D38 (supersedes D31's on-demand rule in part) and D39 (the
  default `write` surface of 21 tools, past the ~20-tool heuristic, is
  accepted). The first
  counted block (Haiku, Kibana 9.5.4) is committed with its generated summary
  in `scripts/experiment/runs/claude-e2e/counted-2026-10-17/`.

### Fixed

- **`create_data_view` refuses a time field the index does not have.** Kibana
  stores any string as a new view's time field, so
  `create_data_view(index_pattern="kibana_sample_data_flights",
  time_field="@timestamp")` succeeded although flights' date field is
  `timestamp`, and `create_dashboard` refused the view later (reported by a
  study run on 0.3.0). The tool now checks the time field the way
  `update_data_view` does (D36): it must be a date field (`date_nanos`
  included) of the pattern, else the error lists the pattern's date fields and
  no data view is left — Kibana's public API cannot list a pattern's fields
  without creating a view, so the view is created, checked and deleted again;
  if that delete fails, the error names the view's id and the
  `update_data_view` / `delete_data_view` call that fixes or removes it. A
  pattern that matches no index yet is still accepted unchecked. A create under
  a name already used (the name defaults to the pattern) now adds the existing
  view's id and names `update_data_view` to Kibana's `Duplicate data view`
  error. See D43 and the [tool reference](docs/tools.md#data-management-toolbox).
- **A Claude-tier run that never started reports why.** When seeding the task
  or launching `claude` raised (no CLI on PATH, Kibana down), the test's first
  assertion read the missing leak flag as a leak and said the API key appeared
  in the output. The harness error is now asserted first and names the fix
  (`claude auth status`; `scripts/stack.sh up && scripts/stack.sh seed`), and
  the test also asserts the run is valid — the CLI ended with a result event
  or timed out — as `scripts/experiment/CLAUDE_E2E.md` requires for a pass.
- **Docs match the shipped tiers and tools.** `CONTRIBUTING.md` names Claude
  for `make test-e2e` and lists `make test-e2e-local`; the README lists
  `e2e_green` among the criteria that need the dev stack up and says the
  LM Studio tier runs three of the four tasks (not `fix_rule_threshold`);
  `docs/e2e-setup.md` covers installing Claude Code, `claude auth login` and
  `claude auth status`, which the gate's NO-GO text points to; the tool
  reference lists the three `add_esql_*_panel` write tools in the dashboards
  and annotations tables; D33 carries the scope note D38 narrowed it with; and
  the roadmap files `update_alert_rule` returning the rule's detail as open
  work, with the addressed `params` item marked done.

- **The server's MCP instructions follow the published tools.** They always
  described the dashboards flow (`list_data_views` → `describe_data_view` →
  `create_dashboard`), even on a surface without those tools — the `alerting`
  toolbox alone, the `read` tier, or a `KIBANA_MCP_TOOLS` list without them.
  That text is now sent only when all three tools are published; any other
  surface gets a generic text that names no tool. The default selection keeps
  the exact text it had. See
  [Server instructions](docs/configuration.md#server-instructions).
- **The streams ephemeral certification waits for Kibana's own Streams
  startup.** `scripts/ephemeral_stack.sh` started the test as soon as
  `/api/status` answered 200, about 2 s before Kibana's Streams plugin
  finished creating the wired roots under its lock, so the first call could
  fail with a 409 ("Could not acquire lock for applying changes") or
  `no_shard_available_action_exception`. It now waits up to 120 s for Kibana
  to log `Streams preconfigured successfully`, and fails naming that line if
  it never appears.
- **The replay tier no longer inherits an exported tool selection.** The
  harness passed the whole environment to the replayed server, so an exported
  `KIBANA_MCP_TOOLS` (or `KIBANA_MCP_TOOLBOXES`) silently replaced the surface
  each transcript was recorded against and failed every replay. It now drops
  `KIBANA_MCP_TOOLS`, `KIBANA_MCP_TOOLBOXES` and `KIBANA_MCP_TIER` from the
  inherited environment before applying the transcript's own settings.
- **Docs describe tool selection as it ships.** The architecture page, the
  tool reference, the regeneration guide and the bug-report template now name
  `KIBANA_MCP_TOOLS` beside `KIBANA_MCP_TOOLBOXES`; the tool reference's
  "auto-filled `time_field`" heading and the sentences around it, garbled in
  an earlier edit, are restored, so links to that section work again; the
  live space gates' docstrings and the roadmap state the current tool counts
  of their toolbox sets (29 and 20 at `write`).
- **The local-study results page no longer states a tool count the runs did
  not record.** It printed `local_study.json`'s current `expected_tools` (now
  33) as the count the committed runs used (they ran with 25 and did not
  record it). `local_run.py` now lists the server entry's tools once per
  `pilot`/`full` invocation and stamps the count on every run record as
  `server_tools`; `local_analyze.py` carries it into `analysis.json`; and
  `local_report.py` states the count(s) from the records, or says in words
  that the records do not carry one.

## [0.3.0] - 2026-10-12

### Added

- **`list_rule_types` (alerting, read).** Lists the rule types this Kibana
  offers with the consumers the caller may create each under and its licence
  status, so `create_alert_rule`'s `rule_type_id` and `consumer` no longer have
  to be known in advance. It does not describe `params`: Kibana's API publishes
  no params schema. Shipped from the alerting toolbox's recorded next work.
- **`KIBANA_MCP_OTEL_TRACEPARENT_FROM_ENV`** (default off): with OTel export
  on, the server parents all its spans under the W3C `TRACEPARENT` it was
  started with, so a stdio client that passes trace context only through the
  environment (Claude Code in `-p` mode) sees the server's spans in its trace.
- **Three-arm analysis and the live cross-check for the rerun.**
  `efficiency_analyze.py` adds `with-mcp-es` to the summaries when its runs
  are present and writes its comparisons with `no-mcp` and `with-mcp` under
  `pairs` (own RNG streams; two-arm output byte-identical to before).
  `live_crosscheck.py` (`specs`, `capture`, `build`) compares the transcript
  pipeline with what Claude Code, the hook and the runner emitted live into
  the Honeycomb dataset `mcp-for-kibana-live`, and the hook's per-run rollups
  with the transcript values, run by run.
- **`live_report.py`**: the live rerun's results page (three arms, the live
  telemetry and what Honeycomb reproduced), every number read from
  `runs/efficiency/live/analysis.json`, `honeycomb_crosscheck.json` and the
  run records; reuses `efficiency_report.py`'s helpers and style.
- **`run_blocks.sh --skip-done`** (additive): skips a cell whose run directory
  already holds a `record.json`, so an interrupted chunk of the efficiency
  study resumes where it stopped.
- **A third arm for the efficiency study rerun**, `with-mcp-es` (additive;
  `with-mcp` and `no-mcp` are unchanged). `efficiency_run.py --arm with-mcp-es`
  registers mcp-for-kibana plus Elastic's Elasticsearch MCP server
  (elastic/mcp-server-elasticsearch v0.4.6, Docker image pinned by digest,
  stdio) so the model can look at the data through a tool instead of curling
  Kibana's console proxy. The runner mints a per-run Elasticsearch API key that
  can only read the web-logs data stream, passes it only to that server's
  config and invalidates it after the run; the relay scrubs it and the record
  keeps the key id, privileges and whether it was invalidated or seen. The
  agent-signals hook names the answering server (`agent.tool.mcp_server`).
  `run_blocks.sh --three-arms` runs nine cells per block with the arm order
  rotated by block, and passes extra runner flags after `--`. Setup, the
  server's caveats and the smoke run: `scripts/experiment/LIVE_RERUN.md`.
- **Local-model study: harness loading and late sends.** `lmstudio.load:
  harness` loads each study model at its maximum context through LM Studio's
  REST API and unloads the previous study model, so the study runs with JIT
  loading off; `local_run.py send-pending` sends the stored spans of runs made
  without the Honeycomb key.
- **Local-model study results page.** `scripts/experiment/local_report.py`
  builds the page from `runs/local/<phase>/analysis.json`, the config and the
  recorded environment: pass rate by chain length per model with Wilson
  intervals, where chains break, tool-call failures and cost per step.
- **Live telemetry for the efficiency study rerun** (opt-in).
  `efficiency_run.py --live-telemetry` gets every signal at run time from the
  component that owns it: Claude Code's own spans and log events (prompt,
  response and tool content; never raw API bodies), the server's tool-call
  spans, a silent Claude Code hook (`agent_signals_hook.py`) that emits the
  `agent.*` signals of SIGNALS.md per tool call with the same classifier as
  the transcript pipeline, and a runner root span with the outcome and per-run
  rollups, all in one trace per run. A loopback relay (`live_telemetry.py`)
  scrubs the Kibana and Honeycomb keys and the account identity attributes,
  keeps a copy per run and forwards to a study dataset; the Honeycomb key
  never reaches Claude Code, the model's shell or the server. The mode also
  turns on the fixes parked after the first study (first result event, denials
  from the whole stream, sample data checked not reinstalled, prompt v2) and
  offers `--key-out-of-model-env` and `--server-label` for the open decisions.
  `live_smoke.py` proves the path in one probe run; `otlp_sink.py` records
  what any OTLP exporter sends. Findings and the command sequence:
  `scripts/experiment/LIVE_RERUN.md`. Without the flag the runner is unchanged.
- **Cloud sessions start ready to work.** A SessionStart hook in
  `.claude/settings.json` runs `scripts/cloud-session-start.sh`, which starts
  `dockerd` (the environment snapshot keeps the images, not the daemon) and runs
  `make setup` (the clone is fresh each session). It exits at once outside a
  Claude Code cloud session. Ported from kibana-py. `.claude/settings.json` is
  the one tracked file under `.claude/`; the rest stays ignored.
- **Efficiency study runner.** `scripts/experiment/efficiency_run.py` drives
  `claude -p` through one end-to-end web-logs task (explore the data view,
  build a dashboard, create a 5xx alert rule) with and without the server, on
  an identical prompt and identical built-in tools. Each run keeps its
  transcript, metrics, success check and produced objects under
  `scripts/experiment/runs/efficiency/`, resets Kibana to its pre-run state,
  and sends one OpenTelemetry trace to Honeycomb when `HONEYCOMB_API_KEY` is
  set. `.claude/settings.json` allows that one command, so a cloud session can
  launch the runs.
- **Efficiency study analysis.** `scripts/experiment/efficiency_analyze.py`
  (stdlib only) re-derives every full-study run's metrics from its transcript
  and writes `scripts/experiment/runs/efficiency/full/analysis.json`: per-run
  metrics, a per model × arm summary (strict and lenient pass counts; median,
  mean and IQR of cost, tokens, turns, tool calls and duration) and the
  with-minus-without difference and ratio of medians per model and pooled,
  with a seeded 95% bootstrap CI on all runs and on passing runs. It measures
  at the first `result` event, because `parse_stream` keeps only the last one
  and 8 no-mcp runs carry a second, one-turn result after a hung background
  task was killed; the all-results totals are kept as a sensitivity check.
  Permission denials are counted from the stream, and each run records how its
  alert rule got enabled.
- **Agent observability signals for the efficiency study.**
  `scripts/experiment/SIGNALS.md` defines a three-tier signal catalogue:
  OpenTelemetry GenAI semconv 1.41 attributes, generic `agent.*` agent-health
  signals grouped by operator question (outcome; effort and cost; where time
  goes; tool reliability with error classes, hidden failures, retries and
  recovery; safety: secret exposure, environment enumeration, permission
  denials, out-of-workdir paths, curated-tool bypass; harness anomalies), and
  `study.*` dimensions. `efficiency_analyze.py` now derives these signals for
  every run and writes them to `analysis.json`, together with per model × arm
  summaries and bootstrap comparisons; the existing metrics and comparisons
  are unchanged. The secret scan matches the runs' Kibana API key exactly
  (without writing it anywhere) and generic credential patterns. It finds the
  key in 2 of 90 no-mcp runs and in 0 with-mcp runs. The new
  `scripts/experiment/efficiency_honeycomb.py` sends the study to the Honeycomb
  dataset `mcp-for-kibana-study` as `invoke_agent`/`chat`/`execute_tool`
  traces carrying these signals. It redacts content, refuses to send if the
  key or any credential pattern remains, checks token and tool-call totals
  against `analysis.json`, and has `--check` and `--dry-run` modes.
- **Study wrap-up.** `scripts/experiment/WRAP_UP.md` is the single overview
  after the 10–12 October sessions: the three studies' status (study 1
  complete; the live-telemetry rerun and the local study stopped early), what
  study 1 showed, the lessons for designing and running the next studies, the
  owner's open items and where every file lives. The partial data of studies
  2 and 3 and the Honeycomb datasets stay until the next studies complete.
- **The study names the agent, not just the models.** The results page and
  the design record state that every run drove the Claude Code agent headless
  (`claude -p`), so the numbers describe Claude Code with each model, not the
  bare models.
- **Efficiency study design record.** `scripts/experiment/STUDY_DESIGN.md`
  holds the study's ten decisions with the question, the options considered
  and what was settled, the background research (brief, statistics for
  repeated agent runs, Kibana release check), the findings from the runs and
  the facts checked during the design. The study's working board keeps only
  the current state and links here.
- **Efficiency study results page.** `scripts/experiment/efficiency_report.py`
  (stdlib only, deterministic) writes `<out>/index.html`, a claude.ai artifact
  body, and copies the chosen snapshot PNGs to `<out>/img/`. Every number is
  read from `analysis.json`, the run records or the snapshots directory, and
  the page stamps the commit and SHA-256 of the `analysis.json` it read. It
  answers first, then covers what was compared (with a diagram of both arms),
  results by model with a ratio chart, why the server arm is cheaper (model
  calls against tokens per call, a to-scale timeline of a typical Opus run per
  arm built from its transcript, and a time-split chart), reliability, safety,
  the snapshots, and method. Tokens per call are reported as measured (1.13×
  pooled, 1.45× for Sonnet), and the page notes that the API key was also in
  the shell environment of the server arm.
- **Honeycomb cross-check of the efficiency study.**
  `scripts/experiment/efficiency_crosscheck.py` recomputes 320 of the study's
  numbers with 18 Honeycomb queries over the run traces: `capture` stores each
  query result (spec, rows, run link) under
  `scripts/experiment/runs/efficiency/full/honeycomb/`, and `build` compares
  them with `analysis.json` into `honeycomb_crosscheck.json`. 153 match
  exactly, 156 differ only by Honeycomb's percentile rule (the observation at
  index floor(p·n), verified against our runs), 2 differ for an explained
  reason (COUNT_DISTINCT is an estimate; the AI conversation view counts tokens
  on chat spans only), 8 bootstrap CIs are not expressible and 1 value was
  never sent; none disagrees. `scripts/experiment/honeycomb_report.py` renders
  the cross-check as a report page (verdict, method-difference chart, each
  query explained with its link, the full table, gaps and instrumentation
  recommendations).
- **Local-model study harness.** `scripts/experiment/local_run.py` drives LM
  Studio models through mcp-for-kibana on a web-logs chain of growing length
  (L1 describe the data view; L2 adds a two-panel dashboard; L3 adds an enabled
  5xx alert rule; L4 adds a panel edit and a read-back of the rule), with a
  strict check per step. Every study value lives in one config,
  `scripts/experiment/local_study.json`. `preflight` runs read-only checks and
  names the fix for each failure (it reads `~/.lmstudio/mcp.json` and never
  writes it). `pilot` and `run` resume after a crash, reset Kibana after every
  run, retry runs where the environment failed, and keep each run's prompt,
  stream, response, artifacts and spans. Each run is sent live to Honeycomb as
  an OpenTelemetry GenAI trace with the agent.* and study.* signals, after
  redaction and a check that no secret remains. The runner reads the first
  final stream event, counts denials from the stream, checks sample data with
  `GET /api/sample_data` instead of reinstalling it per run, and keeps the
  Kibana key out of the prompt. `scripts/experiment/local_analyze.py` writes
  pass rates per model × level with Wilson intervals, pass^k, medians per step
  and the chain-length breakdown, and supports the Honeycomb cross-check.
  `scripts/experiment/LOCAL_STUDY.md` is the runbook for the Mac session. The
  harness is tested end to end against fake LM Studio, Kibana and Honeycomb
  servers (`tests/unit/test_local_study.py`); the real pilot runs on the Mac.

### Changed

- **No model is privileged in the live-model tests (D33).** `make test-e2e`
  drives the model `LMSTUDIO_MODEL` names and fails with the fix when it is
  unset; `google/gemma-4-12b-qat` is no longer the fallback or "the reference
  model". D18's measurements stay as evidence; its reference status is
  superseded.
- **The Definition of Done needs no LLM** (D31). `e2e_green` is `n/a` in
  `dod.config`, as it already was in every `.github/dod` config, so `make dod`
  can reach GO on CI and in a Claude Code cloud session. The replay tiers
  (`e2e_replay_green`, `wheel_replay_green`) carry the per-change guarantee; the
  three live-model tests run on demand with `make test-e2e` when a change
  touches tool names, descriptions or schemas.

### Fixed

- **`create_dashboard` accepts a time-series panel without `time_field`.**
  The panel schema says `time_field` is filled in from the data view when
  omitted, but a `date_histogram` panel without it was rejected before the
  server could fill it in. In the efficiency study this failed the first
  `create_dashboard` call in all 90 with-server runs. The server now fills
  in the data view's time field first. The pre-flight rejects a
  `date_histogram` only when the data view has no default time field, and
  the error names the field to set (`time_field: '<field>'`). This applies
  to `create_visualization`, `add_panel` and `update_panel` too. Tool names,
  descriptions and schemas are unchanged (D32).
- **A wrong dashboard or alert-rule id names the fix.** An empty `dashboard_id`
  reached the caller as a bare "Error calling tool" (kibana-py's unmapped
  ValueError), and an id that matched nothing returned Kibana's "Saved object
  [alert/<name>] not found". Both now say where a valid id comes from
  (create/search or create/list tools) and that a title or name is not an id.
  Seen in the local-model study: small models passed dashboard titles, rule
  names and empty strings as ids.
- **The local study expects the alerting toolbox's 25 tools.** Its server
  entry (dashboards, data-management, alerting at `write`) gained
  `list_rule_types`; `local_study.json`'s `expected_tools` and the runbook
  said 24, so preflight failed.
- **No-mcp runs in live mode now land in one trace.** Claude Code 2.1.296
  starts its first query before its tracer is ready when it has no MCP server
  to connect: no `claude_code.interaction` span, `TRACEPARENT` ignored, every
  model and tool span its own trace (found in the rerun's smoke run). In live
  mode the runner now connects a tool-less stdio MCP server
  (`scripts/experiment/trace_anchor_server.py`) in the no-mcp arm; the model's
  tools and first prompt are unchanged (5,047 tokens with and without it).
  `--no-trace-anchor` leaves it out; the record says `trace_anchor`.
  Details: `scripts/experiment/LIVE_RERUN.md`, "The no-mcp trace anchor".
- **Span message fitting always terminates.** `efficiency_honeycomb.fit` re-truncated
  the same 221-character leaf forever once every leaf sat at its 200-character
  floor and the JSON still exceeded the cap; a 75-tool-call local-study run
  stalled the full run for four hours. It now falls back to the byte cut when
  truncation makes no progress.
- **Local-study preflight reads Kibana's version with the key.** Real Kibana
  answers an anonymous `/api/status` without the version, so preflight failed
  on a correct 9.5.5 stack.
- **The commit-msg stage runs only the message hooks.** Without
  `default_stages`, every file hook also ran at commit-msg, so CI's per-commit
  message loop re-ran the full file-hook set for each commit (about 26 s per
  commit) and the 89-commit 0.3.0 PR exceeded the job's 10-minute limit.
  `default_stages: [pre-commit]` leaves the pre-commit hook set unchanged; the
  commit-msg pass now runs Conventional Commit and the provenance trailer
  check (0.19 s).

### Security

- **multidict 6.7.1 → 6.9.1 (CVE-2026-104874).** A transitive dependency
  (`kibana-py[async]` → `aiohttp`/`yarl`); `pip-audit` failed the
  `audit_clean` gate on main. Lockfile regenerated with
  `uv lock --upgrade-package multidict`; `make audit` is clean again.

## [0.2.0] - 2026-10-04

### Added

- **Kibana 9.5 is supported alongside 9.4** (D30, superseding D29). The
  supported set is kibana-py's `kibana.SUPPORTED_VERSIONS` — today 9.5.4 and
  9.4.7 — and the CI contract job runs once per version in it, contract tier and
  e2e replay both. `scripts/stack.sh up` takes an `ES_LOCAL_VERSION` override, so
  one script provisions either line (`CONTRIBUTING.md` shows how). No server code
  changed: on 9.5.4 the contract tier passed 125 tests, the e2e replay 4 and the
  live-model gate 1 (2026-10-04).
- **`wheel_replay_green`: the replay tier against the installed package.** Every
  other live tier runs the checkout; this DoD criterion builds the wheel,
  installs it into a fresh venv with `pip` (dependencies resolved from the
  `pyproject.toml` ranges, as a PyPI install resolves them, not from `uv.lock`)
  and replays the recorded sessions with the server launched from that venv
  (`scripts/checks/wheel-replay.sh`, `KIBANA_MCP_SERVER_BIN`). Required locally
  and in CI's contract job, on every supported Kibana line.

### Changed

- **kibana-py 0.6.0 is the minimum** (was 0.5.0), and older releases are no
  longer supported: the project is pre-production and carries no compatibility
  burden for earlier client versions. 0.6.0 is the first release that supports
  Kibana 9.5 — it gives `dashboards.get_all()` the same `dashboards`/`total`
  envelope on 9.5 that `search_dashboards` reads on 9.4, where 0.5.0 on 9.5
  would return an empty list without an error. No gateway code changed: the
  four Fleet routes whose answers changed in 0.6.0 and the significant-events
  methods that now raise `KibanaVersionError` on 9.5 are not called by this
  server. Contract tier green on 9.4.7 — 125 passed, 2026-10-04.
- **fastmcp 4 is supported**: the range is `fastmcp>=3.4.7,<5` (was `<4`),
  and the lock and the container image use 4.0.10. No server code changed;
  the unit, contract, ephemeral and live-model tiers are green on it.
- **The reference stack tracks the newest supported Kibana, 9.5.4** (was
  9.4.3), in `.env.example`, `.env.ephemeral.example` and the cloud-setup
  fallback — the line the dev stack, both ephemeral tiers and the live-model gate
  run on. `tests/unit/test_stack_pin.py` fails when a kibana-py release moves its
  newest supported version, until both pins follow. The version claims in the
  README, the docs site, the architecture notes, the user guide, the brief and
  two toolbox contracts now name 9.4 and 9.5 (tested on 9.4.7 and 9.5.4).
- **Scope is Basic-only, and both front doors say so.** `README.md` and
  `docs/index.md` gain a *Licensing and scope* section: every tool this server
  registers works on a Basic license, and functionality that needs a paid Elastic
  subscription is out of scope. The corollary is that Kibana ships its own MCP
  server as part of Agent Builder, whose APIs require an Enterprise subscription,
  so a deployment on that tier already has an official one.
- **Subscription-gated surfaces are recorded as out of scope, not deferred.** The
  roadmap no longer tracks them as open work, and the spec corpus
  (`brief.md` non-goals; the `alerting`, `cases`, `observability`,
  `security-detections` and `platform-admin` contracts, all bumped to Draft v1.1),
  `docs/tools.md`, `profiles/README.md` and the three toolbox module docstrings
  now say out of scope where they said deferred. Nothing was ever built for these
  surfaces, so no tool changed: observability SLO reads, `platform-admin` logstash
  pipeline reads, the observability AI-assistant tool, the `security-ai` toolbox,
  `security-entity-analytics`, the `ai-automation` toolbox, and `alerting`
  maintenance windows.
- **The scope decision is in the ledger.** `docs/spec/decisions.md` gains **D28**
  (Basic-only is the boundary, not a stage) under *Scope and licensing*, so a
  rebuild does not re-file the dropped surfaces; `brief.md` and the roadmap cite
  it. The ledger bumps to Draft v1.1.
- **Two personas are withdrawn rather than planned.** `observability-sre` and
  `soc-analyst` can never graduate to a runnable profile — the capabilities that
  define them (Platinum SLOs; an Enterprise `.gen-ai` connector) are out of scope —
  so `profiles/README.md` gains a ⬛ *withdrawn* status instead of leaving them
  listed as forthcoming.
- **`e2e_green` runs all three live-model gates**: the flights dashboard plus
  the dashboards and alerting space chains, one per capability D18 names. The
  reference model `gemma-4-12b-qat` passed both space chains 5/5 on Kibana
  9.5.4 (2026-10-04, `scripts/experiment/runs/adhoc.jsonl`) and is now the
  `LMSTUDIO_MODEL` fallback in every live-model test (was `gpt-oss-20b`, which
  fails the space gates). The gate writes its run records to its own log dir,
  so `make dod` never modifies the tracked run files. `gemma-4-26b-a4b-qat` was
  measured as a faster alternative and not adopted: it built one dashboard in
  five in the default space.

### Security

- **`make audit` is clean again.** Four transitive dependencies carried
  published advisories; the lock moves each past every fixed version: anyio
  4.14.1 → 4.15.1 (3 advisories), pyjwt 2.13.0 → 2.15.1 (12), urllib3 2.7.0 →
  2.8.0 (3), virtualenv 21.6.0 → 21.14.5 (4; python-discovery 1.4.4 → 1.6.1
  follows it). None is a direct dependency, so `pyproject.toml` does not change
  for them.

## [0.1.0] - 2026-08-21

### Added

- **Regeneration corpus** (`docs/spec/` + root `AGENTS.md`): the durable
  source of truth for rebuilding the server from documents — charter, design
  doctrine with system invariants, a decisions ledger distilling the live
  probes and recorded choices, per-toolbox behavior contracts, and a
  regeneration brief that ranks what is authoritative when documents and
  code disagree.

- **MCP server for Kibana 9.4+** over a hexagonal (ports-and-adapters) core,
  powered by [kibana-py](https://github.com/pedro-angel/kibana-py). Runs as a
  stdio server for a single local user or a stateless streamable-HTTP server in a
  container for multiple users; each request carries the caller's own Kibana API
  key so Kibana RBAC and audit logging stay per-user.
- **10 composable toolboxes / 133 tools**, enabled per deployment via
  `KIBANA_MCP_TOOLBOXES` (default `dashboards,data-management`):
  `dashboards` (11), `data-management` (10), `alerting` (11), `cases` (6),
  `platform-health` (3), `observability` (10), `security-detections` (25),
  `platform-admin` (10), `streams` (12), and `fleet` (35).
- **Tiered write safety.** Every tool is classified `read` / `write` /
  `destructive` (64 / 40 / 29); `KIBANA_MCP_TIER` caps which tiers are visible,
  and a call to a tool above the cap is rejected server-side, not merely hidden.
- **VizSpec → Lens translation.** A flat declarative chart spec is translated
  server-side into Kibana Lens payloads across 12 chart types, so small local
  models never have to emit deeply-nested Lens JSON.
- **In-band documentation resources** (`docs://user-guide`, `docs://tools`,
  `docs://troubleshooting`) served by the running server.
- **Optional OpenTelemetry** span export per tool call (`otel` extra,
  `KIBANA_MCP_OTEL_ENABLED`, off by default).
- **Container image** published to `ghcr.io/pedro-angel/mcp-for-kibana`.
- **Machine-enforced architecture**: import-linter contracts keep the hexagonal
  boundary; the domain core and ports import no framework or `kibana-py`.
- **Typed public API.** The package is checked with `mypy --strict` and ships a
  `py.typed` marker, so consumers type-check *through* it: a `dict` in a port
  signature is `dict[str, Any]`, not an implicit `Any`. Enforced by the
  `types_clean` gate and by `make lint` / `make check`.
- **Deterministic e2e replay tier** (`make test-e2e-replay`, marker
  `e2e_replay`). A real MCP client replays a *recorded* real-model turn over
  real stdio against a real server and a real Kibana, with no LLM in the loop —
  so the surface a model actually touches is certified on every PR, not only
  where a GPU happens to be. It asserts that the tools still exist under the
  same names, that arguments a real model produced still validate against the
  live input schemas, that arguments the runtime rejected are still rejected,
  and that the server's error guidance still says what lets a model
  self-correct. It does **not** certify that a model can choose those calls;
  that remains the live `e2e` tier's claim alone.
- **Container healthcheck.** The image declares liveness (the venv's own
  interpreter, so no new packages) asserting only that the server answers
  HTTP — deliberately not Kibana connectivity, which would restart-loop a
  healthy container whenever Kibana was unreachable.
- **One-shot Definition-of-Done runs.** `KIBANA_MCP_DOD_CYCLE_STACK=1` lets the
  gate stop the dev stack between the tiers that need it up and the ephemeral
  tiers that need it gone, so `make dod` can reach GO in a single pass.
- **Tooling**: a self-documenting `make` facade, a Definition-of-Done gate
  (`make dod`), and six test tiers (unit, contract, e2e-replay, e2e,
  streams-ephemeral, fleet-ephemeral) against live Kibana 9.4.3.
- **Server-usability report** ([`docs/server-usability.md`](./docs/server-usability.md)):
  twelve local models measured against the live e2e gate, three runs each. Seven
  drive the dashboards path 3/3, including a 3B model — the toolbox design, not one
  model's tool grammar, carries the path. Includes a control arm running the same
  task through the raw Kibana REST API plus its navigable OpenAPI specification:
  0 of 27 attempts produced a valid dashboard, against 8 of 9 through the curated
  tools, using triple the output tokens and triple the wall clock.
  Also measures what the tool surface *costs*: three Claude models driving a real
  coding agent against the same Kibana, with and without this server, 27 runs at
  zero permission denials. On `claude-opus-5` the median run without the server
  took 31 turns, 30,650 output tokens, $1.88 and 447 s; with it, 11 turns, 4,025
  tokens, $0.44 and 66 s. `claude-sonnet-5` shows the same shape. Reported with
  the failures: `claude-haiku-4-5` fails most runs in every arm, and one earlier
  configuration made the server *counter-productive* — a prompt that spelled out
  the curl recipe led the agent to ignore the registered tools entirely.
- **Space-targeted dashboards + data-management tools.** All 21 tools in the
  `dashboards` and `data-management` toolboxes — including the 5
  destructive-tier ones — gain an optional `space` parameter that
  fail-closed targets a Kibana space via kibana-py's
  `client.space(id, validate=True)`; a nonexistent space is rejected with
  guidance before any other work runs, rather than silently landing in an
  invisible orphan namespace. Additive and default-off: a call without
  `space` is byte-identical to before, in behavior and result shape. When
  `space` is set, dict-returning results echo `"space"`, not-found errors
  gain a `(in space '<id>')` suffix, dashboard links carry a `/s/<space>`
  prefix, `create_short_url` rejects a `/s/`-prefixed path, and saved-objects
  export/import can clone or overwrite across spaces. See
  [Tool reference](docs/tools.md#space-targeting)
  and [Configuration](docs/configuration.md#space-targeting).
- **Space targeting extended to alerting, cases, and security-detections.**
  All 42 tools in those three toolboxes gain the same optional `space`
  parameter — 63 space-aware tools in all — with the identical fail-closed
  validation, dict-result `"space"` echo, and `(in space '<id>')` not-found
  suffix, and no gateway or adapter changes (kibana-py scopes every
  namespace they use). Surfaces that stay instance-global under a space are
  documented rather than papered over: `get_alerting_health`'s report,
  preconfigured connectors, and `namespace_type="agnostic"` exception
  lists; value-list backing indices are per-space and auto-created on first
  write. The remaining toolboxes deliberately take no `space` —
  `platform-admin` manages global objects (spaces, roles),
  `platform-health` and `streams` wrap instance/cluster-global state,
  `fleet`'s space awareness is an opt-in migration, and `observability`
  (half space-scoped, half global APM config) is deferred as a follow-up.
  See [Tool reference](docs/tools.md#space-targeting).

### Changed

- **The distribution is now `mcp-for-kibana`** — the `kibana-mcp` name is owned by unrelated projects on both PyPI and npm, and the "MCP for Kibana" form is the referential construction Elastic's trademark guidelines permit. The import package remains `kibana_mcp`; the console script is `mcp-for-kibana`.
- **Supply chain**: the live-stack CI tiers run only for same-repo refs, matching the image job's fork posture; the container image carries OCI source/license labels and CI attests build provenance; a new wheel gate proves an installed package serves the in-band docs without the repo checkout; the weekly autoupdate workflow documents that its bot PR does not trigger CI.
- **Docs truth pass for the public flip**: corrected the default tool count, documented `KIBANA_MCP_EXPORT_DIR`, stated the export-handle statelessness exception and the endpoint-auth posture, replaced instructions that pointed at a PyPI name this project does not own, added Requirements, coordinated-disclosure and untrusted-content sections, and gave the Code of Conduct a genuinely private reporting channel.
- **docs/roadmap.md no longer cites issue numbers** — the public repo starts with an empty tracker.
- **The project no longer references its own build process.** Design specs,
  implementation plans, environment-research probes and retrospectives were
  being published as documentation pages and pointed at from code comments, the
  README, the Makefile and `pyproject.toml`. Every such pointer now states the
  fact it stood for, the artifacts are removed from the tree (git history is the
  archive), and `tests/unit/test_no_dev_artifact_references.py` keeps them out.
- **CI runs the live tiers per pull request**, not only on pushes to `main`, so
  the `dod-live` fan-in can gate merges.
- **The lint gate declares its own rule set.** `[tool.ruff.lint] select` now
  pins `E4, E7, E9, F` rather than inheriting ruff's implicit defaults, which
  change between releases — ruff 0.16 dropped `E402` and added `I`/`B`/`C4`/`S`/
  `RUF`, so a patch-level dependency bump reported 72 findings in unchanged
  code. The gate's meaning is now the project's to change, not the upgrade's.

### Fixed

- **Dashboards correctness**: data-view names/ids now resolve to the index pattern before Lens translation (was: silently empty charts); `search_dashboards` returns every page (was: first 20); `create_dashboard` preserves filters/query/tags/options on an existing dashboard (was: silently wiped); collapsible sections can no longer be deleted as if they were single panels, and appending panels works on dashboards that contain sections; Streams writes returning `acknowledged:false` now raise; `list_installed_packages` walks the full cursor; ambiguous data-view lookups are rejected with the candidate ids.
- **Security hardening before going public**: untranslated exception text is masked (a malformed env key could previously echo into the caller-visible error and the log); the env fallback key is validated; KQL filter values escape backslashes; empty tool identifiers are rejected up front; HTTP mode enables MCP host/origin protection on loopback binds; connectivity errors no longer disclose the internal Kibana endpoint; `set_stream_processing` requires `confirm=True` to clear all steps; the container healthcheck honours `KIBANA_MCP_PORT`; base images are digest-pinned.
- **LICENSE named the wrong copyright holder** (a copy-paste from the kibana-py sibling) and had a one-word deviation from the canonical Apache-2.0 text; NOTICE now also covers the Elastic-licensed images the dev stack pulls.
- **Package author email was a non-deliverable placeholder** (`noreply@users.noreply.github.com`); now the maintainer's allocated GitHub noreply address, so PyPI metadata carries a real (still private) contact.
- **`KibanaPyGateway` now satisfies its own `KibanaGateway` protocol.**
  `create_agent_policy` required three arguments the port declares optional, so
  a consumer coding against the published port would have hit a `TypeError`.
  Surfaced by the new type gate. No call site changed — every in-repo caller
  already passed them by keyword.
- **Dependency vulnerabilities**: `aiohttp` 3.14.1 → 3.14.3 (PYSEC-2026-3545,
  -3546, -3547) and `cryptography` 49.0.0 → 50.0.0 (PYSEC-2026-3552).
- **Base images are watched.** Dependabot covers the `docker` ecosystem, so the
  image's own OS layer receives security updates rather than only its Python
  dependencies.
- **The e2e harness no longer pins `context_length`.** It sent `8000`, which LM
  Studio treats as a *load* parameter: a value differing from the loaded instance
  spawns a second model instance at that context rather than reusing the
  operator's. Omitting it reuses the loaded model and hands it the operator's full
  context. `nvidia/nemotron-3-nano-omni` went from 0/3 to 3/3 on this change alone
  — at 8000 it spent its budget reasoning and was truncated mid-tool-call.
- **LM Studio load failures now report as environment failures.** A model the
  machine has no memory for was never exercised, yet surfaced as an opaque
  `HTTPStatusError: 400`. The gate now names the cause and points at `lms ps` and
  `lms unload <identifier>`. It fails rather than skips, so the skip-green hole
  guarded in `tests/_stack_env.py` is not reopened here.

[Unreleased]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/pedro-angel/mcp-for-kibana/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/pedro-angel/mcp-for-kibana/releases/tag/v0.1.0
