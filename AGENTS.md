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
   passed) and it has no merge conflict.
2. `KIBANA_MCP_DOD_CYCLE_STACK=1 make dod` returns `VERDICT: GO` at the head's tree, and the
   PR carries a comment with each criterion's result and anything unusual (a rerun and why).
3. **The independent review has no 🔴 findings.** The `PR review` job of `ci.yml` (`review`)
   runs the read-only reviewer as `main` defines it (`.claude/agents/pr-reviewer.md`,
   [REVIEW.md](REVIEW.md) and this file, read from a checkout of `main`, never from the PR) at
   each push and when the PR is marked ready. The `PR review verdict` job (`review-report`)
   keeps its report in one PR comment and fails on a 🔴. `ci` needs both, so the review at the
   PR head is required (D69). Fix every 🔴; fix or answer each 🟡; send each 🟣 to the backlog.
   Put the findings and what you did about them in the verdict comment.
   - The review job holds the maintainer's Claude subscription token
     (`CLAUDE_CODE_OAUTH_TOKEN`) and runs no code from the PR: it reads the head as files, with
     read-only tools. It fails, and so does `ci`, when the token is missing (a Dependabot PR
     gets only Dependabot secrets), on a draft, on a PR to a branch other than `main` (after
     retargeting it, push or close and reopen it), and on a PR from a fork. Fork commits are read,
     then taken onto a branch of this repository and reviewed there. A draft fails rather than
     skips, so its run leaves no green `ci` on the head when the PR is marked ready.
   - The review's parts of `.github/workflows/ci.yml` are everything in it except the entries
     of the other jobs under `jobs:`: the workflow-level keys (`on`, `env`, `permissions`,
     `concurrency`, any `defaults`), the `review` and `review-report` jobs, and the `ci` job. A
     PR runs its own copy of `ci.yml`, so a PR that changes any of them judges itself with the
     changed copy. Its own report does not count: start a fresh subagent whose instructions are
     `git show origin/main:.claude/agents/pr-reviewer.md`, withhold its edit tools where the
     spawner can, give it only the PR number, never the author's reasoning, and put its
     findings in the verdict comment. Review again if later commits change more than the
     findings asked for.
   - A PR that changes the review rules (`REVIEW.md`, this section,
     `.claude/agents/pr-reviewer.md`, or the review's parts of `ci.yml` above) needs the
     maintainer's explicit approval of that change before it merges.

Merge **one PR at a time** with a merge commit, then wait for `main`'s CI on that merge
commit before merging the next. Never rewrite history on someone else's branch, never skip or
disable a test to get green, and never push an empty commit to re-trigger CI.
