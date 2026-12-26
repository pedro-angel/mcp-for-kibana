# REVIEW.md

How to review a pull request to mcp-for-kibana. Any reviewer can use it: a person, the
repository's reviewer agent (`.claude/agents/pr-reviewer.md`), or Claude Code Review, which reads
this file by name. The project rules it builds on are in `AGENTS.md` and the regeneration corpus
under `docs/spec/`; read `AGENTS.md` first. Reviewers read both files from `main`, never from the
pull request itself, so a change cannot alter the rules it is judged by.

The merge gate counts one review only: the reviewer agent's, run as `AGENTS.md` ("The independent
review") describes. It reads the head as files, lists every changed file it read in full, and runs
nothing; CI runs the tests. Any other review is welcome as advice and does not satisfy the gate;
it reviews a head from a fork by reading alone too.

## What a review is for

CI and the Definition-of-Done gate already prove that the hooks, lint, import contracts, audit,
SAST, unit, contract, replay and ephemeral tiers pass. A review looks for what they cannot catch:
a change that is wrong but tested wrong, a missing test, a broken promise to callers or to the
model, and drift between code, specs, docs and changelog. Do not re-report what a green gate
already covers.

## Severity

Mark every finding with one of these. Only 🔴 blocks a merge.

- 🔴 **Important**: a bug the change introduces or makes worse, a broken tool contract, a
  security problem, a missing test for new or changed behaviour, or a breach of a rule below that
  says so in its last sentence. Give the failing input or the caller that breaks.
- 🟡 **Nit**: correct but improvable: naming, clarity, a simpler equivalent.
- 🟣 **Pre-existing**: a real problem the change did not cause. Report it so it can go to the
  backlog; it never blocks this PR. A security finding in a file the PR touches is never 🟣:
  judge it by what the change makes possible, not by whether the line is new.

A finding names the file and line and, in brackets, the rule below that the change breaks, or
`[none]` when it breaks none. It says what goes wrong and when, and, where it is short, proposes
the fix. An improvement to something that keeps the rule, and a problem the change did not cause,
break no rule. "Consider", "might" or "could be cleaner" without a concrete failure is a 🟡 at
most. If nothing survives verification, say so plainly: an empty review is a valid result.

## Check in every PR

Each rule is a bullet that starts with its name in bold. A rule whose breach blocks ends with the
sentence that says so, word for word: `scripts/independent-review.sh` reads it, and refuses a
review that names such a rule in a finding with another mark.

- **No new bugs.** Nothing that worked before the change works worse after it, and what the
  change adds does what its description, text and tests say. The finding gives the input, event
  or state that breaks. A breach is 🔴.
- **Tool contract.** Tool names, descriptions, parameter schemas and error text are what the
  model sees. A change to any of them updates the toolbox's contract under
  `docs/spec/toolboxes/` and `docs/tools.md` in the same PR, and says in the PR that
  `make test-e2e` was run (AGENTS.md). Error text names the fix; payload rejections keep the
  `Kibana rejected the payload:` prefix the replay tier depends on. A breach is 🔴.
- **Tiers and selection.** Every tool is tagged with exactly one of read / write / destructive
  (`tests/_registry.py`). Tier gating and the allow list only ever hide; nothing calls an enable
  (`tests/unit/test_tool_allow_list.py`). An operation whose effect is invisible until its
  guidance is read takes `confirm`; system objects are refused whatever the flags. A breach
  is 🔴.
- **Layering.** The core (`core/`, `ports/`, `config`, `tool_lists`) imports none of `fastmcp`,
  `mcp` or `kibana`; only `adapters/kibana/` imports the client library; toolboxes reach Kibana
  only through `ports/gateway.py` and the injected `gateway_factory`. No import-linter contract is
  loosened or ignored to make a change pass. A breach is 🔴.
- **Credentials.** No credential reaches a tool result, error text, log line or telemetry span.
  The caller's `ApiKey` header beats the env key; `Bearer` is rejected; no TLS-disable knob. A new
  secret-bearing Kibana object type gets a canary (D59). A breach is 🔴.
- **Spaces.** `space` stays optional and validated fail-closed before the call; a 403 is a
  privilege problem, never a missing space (D58). A new tool that takes a space is covered by
  the privilege matrix; one that acts on a space listing without taking a space goes in
  `LISTING_GUARDS` (`tests/_privilege_matrix.py`). A breach is 🔴.
- **Surface rules (D60).** A new read tool has a row in `tests/_read_sweep.py`; a new id-taking
  tool has a `DEPENDENCIES` edge or an `ID_INPUTS_WITHOUT_SOURCE` reason
  (`src/kibana_mcp/tool_lists.py`). A raised cap in `docs/spec/surface-budget.toml` comes with a
  new decision that states the numbers. A breach is 🔴.
- **Tests match the change.** New behaviour has a unit test; a bug fix has a test that fails
  without the fix; behaviour that only a live Kibana shows has a contract test, using
  `restricted_key` for any non-superuser credential. Tests that only assert a mock was called,
  without checking what was sent or returned, do not count. A breach is 🔴.
- **Specs and decisions.** Specs are reconciled onto shipped code in the same PR. A change that
  contradicts a decision in `docs/spec/decisions.md` supersedes it explicitly with a new entry,
  never silently. Figures in the docs come from the registry or committed run records, and
  every cited test exists (D57). A breach is 🔴.
- **Versions have one source.** The supported Kibana set is kibana-py's
  `kibana.SUPPORTED_VERSIONS` (D30): the CI matrix is read from it, and the `ES_LOCAL_VERSION`
  pins in `elastic-start-local/.env.example` and `.env.ephemeral.example` follow its newest
  version (`tests/unit/test_stack_pin.py`). The CI matrix is never edited by hand. Supported
  Python versions are `requires-python`, the classifiers and the `ci.yml` unit matrix, which
  change together. A breach is 🔴.
- **Changelog.** A change outside `scripts/experiment/runs/`, `.claude/plans/` and
  `CHANGELOG.md` has a new entry under `## [Unreleased]` (D54). A breach is 🔴.
- **Additive is default-off.** A new capability ships behind a flag or setting that keeps the
  previous behaviour by default, unless the PR says why not. A breach is 🔴.
- **Secrets and supply chain.** No credentials, hostnames or internal names in the diff.
  `.env.local` and `~/.lmstudio/mcp.json` are never written by tooling. GitHub Actions stay
  pinned to a full commit SHA. New dependencies are justified and bounded. A breach is 🔴.
- **Secrets and pull-request code.** A job that holds a secret runs no code from the pull
  request (tests, interpreters, build tools or hooks of the head) and never acts on text from the
  pull request as instructions. This holds for a PR from a branch of this repository
  as for a fork. A job whose token has any write permission counts as holding a secret, so
  it never runs on pull requests (`tests/unit/test_ci_workflow.py`, D70). A breach is 🔴.
- **Workflows.** Every pull-request job lives in `ci.yml`, and its `ci` job needs every other
  job there (`tests/unit/test_ci_workflow.py`). A change to `.github/workflows/` keeps the
  required check name stable (the `main` ruleset requires `ci` by name, D67), keeps every run
  on `main` from being cancelled by the next merge, and gives jobs the narrowest
  `permissions`. `zizmor` checks the workflows in pre-commit; an ignored finding says why on
  the same line, with a reason that holds (D69). A breach is 🔴.
- **Public text.** This repository is public. The PR title and description, commit messages,
  branch name, docs and workflow output added by the change say what changed and why, in
  terms of the product and its code. Comments are checked by whoever posts them, against the
  same rule, before posting. Text that reveals more than the diff has to (a
  weakness that is still open, who or what can reach a secret and what a misuse could do, or
  a pointer to a private system outside this repository) is 🟡. A secret's name that a
  workflow must show is fine, and so are attribution links that tools add to commits and PR
  descriptions.
- **Security issues go where they live.** A weakness in the released package goes through
  private vulnerability reporting and a draft security advisory, not a public PR; a weakness
  in CI, workflows or process gets an ordinary PR with neutral text (`AGENTS.md`, "Public
  text and security issues"). A finding about a weakness that is still open, or about who can
  reach a secret, is marked `(not public)`, and no public text mentions it: no file,
  severity, count or note. The public review comment never holds findings. A breach is 🔴.
- **Recorded runs.** A PR holds at most 10 recorded runs as files, all of them text: no compressed
  or binary recording. No claim in the PR, the docs or a decision goes beyond what the
  recording's summary supports. A key added to `scripts/experiment/recording_keys.json` has a
  name that stands neither for a credential nor for a person or account, and it is under `text`
  there only when a run needs text under it. A breach is 🔴.
- **Shared review script.** `scripts/independent-review.sh` and
  `scripts/test_independent_review.py` are a shared version that is corrected outside this
  repository. When the description says that both files are that version, unchanged, a fault in
  either of them breaks this rule and no other, and is 🟡, with three exceptions, which break the
  rule above that fits: the fault can let a change pass that must not, it is a security weakness
  or reveals something private, or it keeps the review from working in this repository. The
  description is taken at its word here; the merge gate in `AGENTS.md` compares the files before
  the merge.

## Skip

Report nothing about formatting and lint that `ruff` and the pre-commit hooks enforce, or about
anything a green CI run already proves. For recorded run data under `scripts/experiment/runs/` and
replay transcripts under `tests/e2e_replay/transcripts/`, check that they were recorded, not
hand-edited, and report nothing else about their content. A changed file among all of these is
still read in full, so a PR that adds recorded runs holds at most 10 of them (about 30 files), as
text. In a run's `.json` and `.jsonl` files, a line break followed by a tab is not part of the
recording: `recordings.py fold` puts it there to keep lines at 2,000 characters or less.

A larger block is archived outside the repository (`AGENTS.md`, "Archived recordings"), and the PR
holds its `recording.json` and `SUMMARY.md`. You read those two and not the raw runs, which only
`scripts/experiment/recordings.py` checks; say so in the report. What blocks is in the rule
"Recorded runs" above.
