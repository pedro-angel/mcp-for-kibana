# Agent guide

You are working on **mcp-for-kibana**: an MCP server exposing Kibana to LLMs
through curated, tier-gated toolboxes over a hexagonal core. The durable
source of truth is the **regeneration corpus** — start there, not in the code:

1. [docs/spec/brief.md](docs/spec/brief.md) — what this is, values, non-goals.
2. [docs/spec/design.md](docs/spec/design.md) — load-bearing shape, system invariants.
3. [docs/spec/decisions.md](docs/spec/decisions.md) — settled decisions with
   evidence; supersede explicitly, never silently.
4. [docs/spec/toolboxes/](docs/spec/toolboxes/) — per-toolbox behavior contracts.
5. [docs/spec/regeneration.md](docs/spec/regeneration.md) — rebuilding rules;
   what is authoritative when documents and code disagree.

Reference material: [docs/tools.md](docs/tools.md) (tool surface),
[docs/architecture.md](docs/architecture.md) (diagrams),
[docs/roadmap.md](docs/roadmap.md) (open work, recorded deferrals).

## Commands

```bash
make setup        # uv sync + git hooks (run once)
make check        # content gates: hooks + lint + audit + sast + unit + docs
scripts/stack.sh up && scripts/stack.sh seed   # live dev stack (seed after EVERY start)
make test-contract / test-e2e-replay           # live tiers
make test-e2e                                  # live model: Claude via claude -p (needs sign-in)
make test-e2e-local                            # live model: LM Studio (small local models)
KIBANA_MCP_DOD_CYCLE_STACK=1 make dod          # full Definition-of-Done → VERDICT: GO
```

**In a Claude Project thread the `SessionStart` hook does not run**, so the
session starts with no `.venv`, no git hooks and no Docker daemon. Nothing
needs it: `uv run` builds `.venv` on first use, the first `make` target that
runs a tool (`test`, `types`, `lint`, `hooks`, `audit`, `sast`, `docs`, `dod`)
installs the git hooks, and `scripts/stack.sh up`, the ephemeral tiers and the
image build start `dockerd` (`scripts/docker-up.sh`). Run one of those targets,
or `make setup`, before your first commit, or the commit-msg hook is not there
to check it.

Live-model tests run on demand, outside `make dod` (D61, superseding D42):
`e2e_green` is `n/a` in every config. **Run `make test-e2e` when a change
touches tool names, descriptions or schemas** — headless Claude Code (`claude
-p`) with only this server's tools through the tasks in
`scripts/experiment/CLAUDE_E2E.md` (eleven tasks, one or more per toolbox and
one at the destructive tier; the seven of block "toolboxes" were not
pre-registered), about 12 minutes; it needs a seeded stack and a
signed-in `claude` CLI, no API key (`claude auth status`), and the model is
`CLAUDE_E2E_MODEL`, default `haiku` (D38). New live tasks go to `make
test-e2e` only. What every gate run and CI run is the replay: recorded
real-model turns for every toolbox (`tests/e2e_replay/transcripts/`; a
toolbox without one fails `unit_green`), replayed from the checkout
(`e2e_replay_green`), the built wheel (`wheel_replay_green`) and the built
Docker image over HTTP with the key in an `Authorization: ApiKey` header
(`image_replay_green`, D62). `make test-e2e-local` runs the LM Studio tests
for small local models — a tool-use model loaded and named in
`LMSTUDIO_MODEL` ([docs/e2e-setup.md](docs/e2e-setup.md)).

The DoD certifies the newest Kibana version the server supports (D30, D53).
Before the seeded-stack criteria (`contract_green`, `e2e_replay_green`,
`wheel_replay_green`, `image_replay_green`, and `e2e_green` where a config
requires it) the gate reads the running Kibana's version
from `/api/status` with the seed key and requires the `ES_LOCAL_VERSION` pin in
`elastic-start-local/.env.example` (in CI: the matrix's version). A stack left on
another version — the older line 9.5.8 after `ES_LOCAL_VERSION=9.5.8 make test-contract`,
say — is NO-GO on each of them, naming
`scripts/stack.sh down && scripts/stack.sh up && scripts/stack.sh seed`; every
GO line names the version it certified. The ephemeral tiers (`streams_ephemeral`,
`fleet_ephemeral`, `fleet_unaware_ephemeral`) run the
`elastic-start-local/.env.ephemeral.example` pin locally: a shell
`ES_LOCAL_VERSION` that differs from it is NO-GO on each of them,
naming `unset ES_LOCAL_VERSION` (in CI they run the matrix's version, D62), and
their GO lines name the line they ran.

A GO is bound to a tree (D55). The gate's header and VERDICT line name HEAD,
the content tree id — uncommitted and untracked files included (also files
marked skip-worktree or assume-unchanged; a submodule by its commit only),
built in a temporary index — and
`clean` or `dirty`; a tree that changed during the run (an edit saved
mid-gate, a `hygiene_hooks` fixer) is NO-GO `tree_stable`. The
log dir `/tmp/dod-<repo>/` is cleared at start and ends with `verdict.json`
(HEAD, tree id, dirty, config and its sha256, every criterion's result, Kibana
version, Claude model, timestamps). To check a claim "GO at `<sha>`": `git
rev-parse <sha>^{tree}` must equal the recorded tree id; a dirty GO certifies
only the commit whose tree matches it.

The suites run as declared (D56). The gate clears `PYTEST_ADDOPTS`,
`PYTEST_PLUGINS`, `PYTEST_DEBUG`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD`,
`COVERAGE_RCFILE`, `KIBANA_MCP_SERVER_BIN` and `KIBANA_MCP_SERVER_IMAGE` (its
header names the ones it cleared), every suite line shows `N passed / M collected` (deselected tests
included in M), and a shell `KIBANA_URL` or `KIBANA_TEST_API_KEY` that differs
from `elastic-start-local/.env.seed` is NO-GO on the seeded-stack criteria,
naming `unset KIBANA_URL KIBANA_TEST_API_KEY`: the gate certifies the seeded
local stack. Both names count in any letter case, and `.env.local` may not set
either. So is a `KIBANA_API_KEY`, `KIBANA_PUBLIC_URL` or
`KIBANA_MCP_PUBLIC_KIBANA_URL` (any letter case) in the shell or `.env.local`, which the replayed
server would read ahead of the seed, and a `UV_*`, `PYTHON*`, `LD_*`,
`KIBANA_MCP_SERVER_BIN` or `KIBANA_MCP_SERVER_IMAGE` line in `.env.local`, which the suites merge back in
after the gate clears the shell.

Fleet space awareness has a tier per mode (D63): the contract tier runs the
awareness-on branches on the seeded stack, and `fleet_unaware_ephemeral`
(`scripts/fleet_unaware_ephemeral.sh`) boots an isolated stack at the
`.env.ephemeral.example` pin (9.6.0; every supported line in CI) with
`elastic-start-local/docker-compose.fleet-unaware.yml` and runs the tests
marked `fleet_unaware`. A test that branches on the mode asks
`tests/_fleet_awareness.py` first, so a stack in the other mode fails it
naming the fix instead of skipping.

`KIBANA_MCP_DOD_CYCLE_STACK=1` only lets the gate **stop** the dev stack between
the seeded-stack criteria and the ephemeral tiers (`scripts/stack.sh stop`:
volumes and `.env.seed` survive). It never starts or restarts the stack: start
and seed it before `make dod`, and after the run it stays stopped — bring it back
with `scripts/stack.sh up && scripts/stack.sh seed` before the next live tier.

## House rules

- **The DoD gate certifies completion, not you.** No completion or release
  claim without `VERDICT: GO` at that exact tree; every change carries a
  CHANGELOG entry — `changelog_entry` (and a `ci.yml` step on PRs) requires
  a new entry under `## [Unreleased]` (a reworded, re-spaced or moved line is
  not one) when anything outside `scripts/experiment/runs/`,
  `.claude/plans/` and `CHANGELOG.md` itself changed since the merge-base with `origin/main` (run `git fetch origin main` first; D54).
- **Never bypass hooks** (`--no-verify` is prohibited); commits are
  Conventional Commits with a provenance trailer (hooks enforce both).
- **Additive is default-off**; error text must name the fix; specs are
  reconciled onto shipped code in the same change-set.
- **Report numbers trace to committed run records** — never hand-transcribe
  results into documents. Tool-surface figures in the docs are checked against
  the registry (`tests/unit/test_docs_counts.py`; a figure that records a past
  state goes in its `HISTORICAL` table), `docs/tools.md` rows against each
  tool's toolbox and tier, and every cited test must exist (D57).
- **Restricted keys come from one fixture** (D58): a contract test that needs
  a credential other than the superuser test key uses `restricted_key`
  (`tests/contract/conftest.py`), never a key of its own; a new tool that
  takes a space gets a privilege-matrix row automatically, and one that acts
  on a space listing without taking a space goes in `LISTING_GUARDS`
  (`tests/_privilege_matrix.py`).
- **Every read tool has a sweep row; the surface has a budget** (D60): a new
  read tool gets a row in `tests/_read_sweep.py` (its ids from the matching
  list tool, or a throwaway object the sweep creates and deletes); a new
  id-taking tool gets a `DEPENDENCIES` edge named in its description, or an
  `ID_INPUTS_WITHOUT_SOURCE` reason (`src/kibana_mcp/tool_lists.py`). A surface
  or tool over its cap in `docs/spec/surface-budget.toml` is trimmed, or the
  cap is raised by a NEW decision that states the numbers and says why the
  growth is worth it — a new tool alone is not a reason.
- **No tool result carries a credential** (D59): the contract and replay
  tiers scan every result a fastmcp `Client` receives (autouse `secret_scan`,
  `tests/_secret_scan.py`) for the seeded canaries (`scripts/canaries/*.json`,
  created by `scripts/stack.sh seed`), the test key and secret-bearing keys
  with a value; a hit fails the test naming the fix. A new secret-bearing
  Kibana object type gets a canary file `scripts/canaries/<canary>.json` and
  a `<canary>:<Kibana API path>` entry in the seed's loop when its API takes
  the `id` in the POST body and returns the secret on GET (else its own seed
  step: D59), and a tool that returns credentials Kibana hands out is called
  through a `Client` in a live test (`tests/contract/test_secret_canaries.py`).
- `.env.local` and `~/.lmstudio/mcp.json` are user-owned: never written by
  tooling or agents.

## Merging a PR

A PR merges only when all of these hold:

1. CI is green on its head (the `ci` check, which passes only when every job in `ci.yml`
   passed, `review-gate` for the review of step 3 included) and it has no merge conflict.
2. `KIBANA_MCP_DOD_CYCLE_STACK=1 make dod` returns `VERDICT: GO` at the head's tree, and the
   PR carries a comment with each criterion's result and anything unusual (a rerun and why).
3. **The independent review has no 🔴 findings on the PR head.** It runs outside CI, in a
   session separate from the one that wrote the change, which never reviews its own work.
   - The review session works in a checkout of `main` and exports the PR head as plain files,
     with the merge-base diff against `main` (`git diff main...<head>`), the list of files
     that diff changes, the commit messages, the branch name and the PR title and description.
     The export writes every tracked file of the head through a scratch index (`git read-tree`
     and `git checkout-index`), never `git archive`, whose `export-ignore` in the head's
     `.gitattributes` could hide files. It runs `checkout-index` as `git --attr-source=<empty
     tree> checkout-index`, where the empty tree is `git hash-object -t tree /dev/null`, so no
     attribute of the head (such as `working-tree-encoding`) changes the exported bytes. It
     deletes symlinks, and renames the head's Claude configuration (`.claude/`, `.mcp.json`,
     Claude's memory files) so that nothing in the export configures a session. It runs the
     reviewer as a headless process with only the tools Read, Grep and Glob: `claude -p
     --restricted --tools Read,Grep,Glob --strict-mcp-config`, with the export as the working
     folder, `--add-dir` for the checkout of `main` and for the change files, and the text of
     `main`'s `.claude/agents/pr-reviewer.md` as the system prompt (`--system-prompt-file`).
     `--restricted` confines the file tools to those folders. The prompt gives it only the PR
     number, the head commit and those paths, never the author's reasoning. No code from the
     pull request runs in the review; CI's other jobs run the tests. The rules come from
     `main`, never from the PR, so a PR that changes them is judged by the old ones.
   - The reviewer's report lists every changed file it read in full. The review session
     accepts a CLEAR only when a command finds that list equal to the list of changed files;
     otherwise it runs the reviewer again.
   - On a CLEAR, the review session posts one PR comment: this `Checked:` line, word for word
     in every summary, so the summary never shows whether a finding was left out:

     > Checked: the diff against `main`, every changed file in full with its callers and
     > tests, and every check in `REVIEW.md`, read from `main`.

     then the 🟡 and 🟣 findings that may be public (see "Public text and security issues"
     below), and, alone on its last line before the footer Claude Code adds, the marker
     `<!-- independent-review: CLEAR <full head sha> -->`. Before posting, commands, not a
     reading, check that each public finding names only files the PR changes and quotes only
     its diff, and that the comment holds no secret value of the session; without that check
     the comment holds only the `Checked:` line and the marker. Once that commit's CI run has
     ended (failed jobs can be re-run only then), it re-runs the run's failed jobs; re-running
     `review-gate` alone also re-runs `ci`. On BLOCKING it posts nothing on the PR and reports
     the findings to the author. In both cases it keeps the full report privately, one file
     per run, and sends it to the author of the change, so no finding left out of the public
     comment is lost. If an earlier review of the same head left a CLEAR comment, a later
     BLOCKING review deletes that comment, or edits its marker out, and then re-runs that
     head's `review-gate` job (`POST repos/<owner>/<repo>/actions/jobs/<job id>/rerun`, which
     also re-runs `ci`), because a check keeps its result until it runs again. If the re-run
     is refused, its report says so.
   - The `review-gate` job of `ci.yml` passes only when the PR has a comment by `pedro-angel`,
     posted through the Claude GitHub App, whose last line is that marker for the exact head
     commit. The job removes Claude Code's footer (`---` and `_Generated by [Claude
     Code](https://claude.ai/code)_`) once from the end before it checks; any other text after
     the marker fails. Any new push, including "Update branch", is a new head and needs a new
     review.
   - Only the review session writes the marker. The author of a change never writes it, never
     edits a comment to add it, and never quotes it.
   - Fix every 🔴; fix or answer each 🟡; send each 🟣 to the backlog. The verdict comment of
     step 2 names only findings that may be public.
   - The review rules are `REVIEW.md`, this file's merge gate,
     `.claude/agents/pr-reviewer.md`, and the review's parts of `.github/workflows/ci.yml`:
     the workflow-level keys (`on`, `env`, `defaults`, `permissions`, `concurrency`), the
     `review-gate` job and the `ci` job. A PR runs its own copy of `ci.yml`, so a PR that
     changes the review's parts of it is checked by its own changed copy; the review reads
     those changes against `main`'s rules. A PR that changes any review rule lists each rule
     change in its description, in words that are safe in public, and needs the maintainer's
     explicit approval of those changes before it merges.

Merge **one PR at a time** with a merge commit, then wait for `main`'s CI on that merge
commit before merging the next. Never rewrite history on someone else's branch, never skip or
disable a test to get green, and never push an empty commit to re-trigger CI.

## Public text and security issues

This repository is public. Everything written on GitHub (PR titles and descriptions,
comments and verdicts, commit messages, branch names, release notes, workflow output) says
what changed and why, in terms of the product and its code. It leaves out:

- a weakness that is still open;
- who or what can reach a secret, and what a misuse could do;
- pointers to private systems outside this repository.

Names the code has to show anyway, such as a secret's name in a workflow or how a workflow is
built, are fine, and so are the attribution links that tools add to commits and PR
descriptions (for example Claude Code's session and project links).

Security issues are handled by where they live:

- **In the released package:** through the repository's private vulnerability reporting and a
  draft security advisory, published with the fixed release (see `SECURITY.md`). The
  advisory's temporary private fork runs no CI and its merge ignores the ruleset, so a fix
  made there passes this merge gate by hand (`make dod`, and the reviewer run as in step 3)
  before the maintainer merges it.
- **In CI, workflows or the development process:** an ordinary pull request through this merge
  gate, with neutral text, for example "the release workflow pins the version of its build
  tools".
- A public review summary leaves out any finding about an open weakness entirely: no file,
  severity, count or note that something was left out. While such a finding blocks a commit,
  nothing public is posted about the review of that commit.
