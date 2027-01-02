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
runs a tool (`test`, `types`, `lint`, `hooks`, `audit`, `sast`, `docs`, `dod`,
`build`, `package` and the live tiers) installs the git hooks, and
`scripts/stack.sh up`, the ephemeral tiers and the image build start `dockerd`
(`scripts/docker-up.sh`). Run one of those targets,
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
  results into documents. The records of a large block are in its archive
  ([Archived recordings](#archived-recordings)). Tool-surface figures in the docs are checked against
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

## Releases

1. **The release PR**, `chore: release X.Y.Z`, goes through [Merging a PR](#merging-a-pr). It changes:
   - the version in `pyproject.toml`, `kibana_mcp.__version__`, `tests/unit/test_scaffold.py` and
     `uv.lock`;
   - `CHANGELOG.md`: `[Unreleased]` becomes `[X.Y.Z]` with the date, under a new, empty
     `[Unreleased]`, and the compare links follow;
   - the status headline of `README.md` and `docs/index.md`, and, for a new minor version, the table
     in `SECURITY.md`;
   - the project site's landing page, `landing/index.html`. `tests/unit/test_site.py` fails until its
     version, Kibana versions and tool counts match the tree. Nothing tests its text: compare what
     each toolbox covers with the table in `README.md` by hand.
2. **The tag.** When `main`'s CI is green on the merge commit, the maintainer pushes the annotated
   tag `vX.Y.Z` on it. `release.yml` publishes to PyPI, installs the package from there and creates
   the GitHub release.
3. **The site.** When `release.yml` is green, run `scripts/site.sh publish vX.Y.Z`. It copies the
   files of `landing/` from the tag to the `gh-pages` branch, byte for byte, checks the page's facts
   first, pushes, and waits until <https://pedro-angel.github.io/mcp-for-kibana/> shows that page.
   The release is done when it says OK. `scripts/site.sh check` repeats the comparison at any time.

The site's own files are changed in `landing/` only, never on `gh-pages`. That branch also holds the
studies and their data, for which it may be the only copy: nothing there is deleted or rewritten.

## Merging a PR

Every check runs before the push that puts a commit on a PR, and CI repeats it as a failsafe. So
a red CI run on a PR means something unexpected happened: find its cause before you fix it. For
each new head of a PR, in this order:

1. **The Definition-of-Done gate says GO** on a clean checkout of the commit:
   `KIBANA_MCP_DOD_CYCLE_STACK=1 make dod`, with the stack started and seeded first. It runs the
   fast checks first (everything that needs neither Docker nor a live stack) and stops there when
   one fails. When they pass it records a quick GO for the commit and goes on with the slow
   suites, and at the end it records the GO. Both records are in the clone's `.git`, for every
   worktree of that clone. A new run that starts without uncommitted files first removes the
   record of an earlier run on that commit, so the last one counts; a run that starts with them
   changes no record. Neither does a run over another config.
2. **The independent review is CLEAR for that exact commit**, with no 🔴 finding that
   stands: see [The independent review](#the-independent-review) below. The author runs
   `scripts/independent-review.sh hand-over <new folder>`, with a folder outside the repository
   that the review session can read, and gives that session the folder and the full commit id.
   For a PR that is not open yet, add its title and the file with its description:
   `hand-over <new folder> "<title>" <body file>`.
   `hand-over` accepts the quick GO, so the review can run while the slow suites do. If one of
   those then fails, the fix is a new commit, which needs its own review. `hand-over` prints
   which files the change touches: look for one that does not belong.
3. **Push**, once the review has posted its comment:
   - an open PR: `scripts/independent-review.sh push`;
   - a new PR: `scripts/independent-review.sh open "<title>" <body file>`, with the same title
     and description. It pushes the branch and opens the PR from the issue that holds the
     CLEAR comment, so CI's first run finds it. If the PR will not be opened, run
     `withdraw <commit>`, which deletes that comment and closes the issue.

   Both need the recorded GO, for which a quick GO is not enough (for a clean merge of `main`,
   below, its own or that of the commit it merges into), and both exit 3 while there is no CLEAR
   yet: wait for the review's message, do not poll.
4. **CI is green** on the PR head, and it has no merge conflict. The ruleset requires the `ci`
   check, which passes only when every job in `ci.yml` passed, `review-gate` included;
   `publish-image` runs only on a push to `main` and is skipped on a PR.
5. **The verdict for the final head is on the PR** as a comment: each criterion's result, what you did about the
   review's findings that may be public, and anything unusual (a rerun and why).
6. **If the pull request changes the shared review script or its test**, the maintainers compare
   both files byte for byte with their shared version. If a file differs, the pull request is not
   merged.

A branch with no open PR may be pushed at any time. The git pre-push hook refuses a push to a
branch with an open PR unless the commit has a recorded GO and a CLEAR marker on that PR, or only
merges `main` into a CLEAR head, with a GO for that head or for the merge itself (below). Every
make target that commits or tests installs it, but not in a clone whose `origin` belongs to
someone else, such as a fork: there they say so. A push to another owner's repository is not
checked, and the hook takes the old URL of a repository that was transferred from another owner
for one; `review-gate` checks the commit either way. For any other push the hook asks GitHub about
the branch, so it needs `gh`, signed in, and `jq`, also for a branch with no PR. The script needs
git 2.41 or later, and so does the hook once the branch has an open PR. In a checkout without the
script (a branch from before it) the hook fetches `main` and runs its copy. Never push with
`--no-verify`.

Three cases differ:

- **A head that only merges `main`** into a CLEAR head, without a conflict, keeps that CLEAR and
  needs no new review ("Update branch", or a local merge you push with `push`). To be pushed it
  needs a recorded GO, its own or the CLEAR commit's, because the review may have started from a
  quick one. `review-gate` checks it: the merge's second parent is in `main`'s
  history on GitHub, the tree is exactly what `git merge-tree` makes of the two parents, and
  repeated merges are walked back to the commit with the marker. A merge that resolved a
  conflict, or that brings in a change to the review rules from `main`, needs a new review. The
  reviewer has not seen how the PR fits the new `main`; CI's tests check that. The final head of a PR still needs a GO
  before the merge: run `make dod` on it and post the verdict (step 5).
  Before the first CLEAR, "Update branch" makes a head that has none, so `review-gate` stays red
  until that head is CLEAR.
- **Dependabot** pushes its own heads, so they reach the PR first. The review takes the PR number
  instead of a folder, and `rerun <dir>` re-runs `review-gate` after its CLEAR.
- **A contributor's fork** also pushes its own heads, and `ci` cannot pass on its PR, because the
  image and live tiers don't run there. Review it first by PR number, as for Dependabot, since
  that runs none of its code. After a CLEAR, fetch that commit (`git fetch origin
  pull/<number>/head`) into a branch of this repository and take it through steps 1 to 6 as a
  new PR that links to the contributor's.

Merge **one PR at a time** with a merge commit, then wait for `main`'s CI on that merge
commit before merging the next. Never rewrite history on someone else's branch, never skip or
disable a test to get green, and never push an empty commit to re-trigger CI.

### The independent review

It runs outside CI, in a session separate from the one that wrote the change, which never
reviews its own work. Below, that separate session is the review session, or review thread.

- **The script.** The review session runs `scripts/independent-review.sh` from a checkout of
  `origin/main`, after `git fetch origin main`. The script refuses to prepare a review when it
  differs from `origin/main`'s copy, so a PR cannot bring the script that reviews it. The steps
  are `prepare <folder> <full commit> <new dir>`, `run <dir>` and, on CLEAR, `post <dir>`.
- **Export (`prepare`).** It fetches `main`, then the commit from the hand-over's git bundle
  into a ref of its own, and stops unless that is the exact commit it was asked to review. It
  writes `main` and the commit as plain files, with the change files next to them: the diff
  from the merge base with `main`, the list of changed files, the commit messages, and the
  branch name, title and description. The export holds every tracked file byte for byte whatever
  the head's `.gitattributes` says, so it never uses `git archive`. It deletes the head's
  symlinks and renames its Claude configuration (`.claude/`, `.claude.json`, `.mcp.json`,
  Claude's memory files, the local one too, and `AGENTS.md`, all in any case), so nothing in it
  configures a session, and tells the reviewer which paths in `moved.txt`. It refuses a changed
  file with a quote, a backslash or a control character in its name.
- **Review (`run`).** Two reviewers read every change side by side, one on Claude Opus and one on
  Claude Sonnet: the names and exact models are `REVIEWERS` in the script. Each is a headless
  process, `claude -p --restricted --tools Read,Grep,Glob --strict-mcp-config`, with the text of
  `main`'s `.claude/agents/pr-reviewer.md` as its system prompt. It can read only the export, `main`
  and the change files. It gets none of the author's reasoning but the PR's own text, and does not
  see the other one's report. No code from the PR runs in the review; `make dod` and CI run the
  tests. The rules come from `main`, so a PR that changes them is judged by the old ones. When a
  reviewer's Read calls left lines out, or its findings are not in their form (see Verdict), `run`
  resumes the same session with the same limits, at most twice, says what is missing, and asks it to
  grade every finding again. It names a changed file by its line in `files.txt`, and a line of the
  report by its number and what is wrong with it, so no text from the PR reaches the prompt, and
  does not ask twice for the same list of lines. The last report counts, and `record.md` shows every
  round's of both. There is no resume after a report that may block: one with a 🔴 anywhere, with a
  finding graded too low, with a line about the verdict that is not exactly `Verdict: CLEAR` or
  `Verdict: INCOMPLETE`, or with no verdict line and the word "blocking". Any other report without a
  verdict line counts as unfinished here. Both reviewers always finish, also when the other one
  blocks or fails. `run` again starts only a reviewer whose report is missing or INCOMPLETE; a
  finished one keeps its report.
- **Verdict.** The change is BLOCKING when one of the two reports is, CLEAR only when both are, and
  INCOMPLETE otherwise, also when a reviewer failed. A report is BLOCKING when it has a 🔴 finding, a
  finding graded too low, or no single `Verdict: CLEAR` line. A finding is graded too low when it
  names a rule of `main`'s `REVIEW.md` that ends with "A breach is 🔴." and is not 🔴. INCOMPLETE
  instead when only that line is missing: the report has no 🔴 anywhere and no other line about the
  verdict, and it says `Verdict: INCOMPLETE`, or has no verdict line and does not call itself
  blocking. INCOMPLETE too when its `Read in full:` list is not exactly the changed files; when it
  has no `Review-rule changes:` section; when its findings are not in the form that the reviewer
  agent file gives, each with a rule of `REVIEW.md` or `[none]` (it needs one line `Findings: none`,
  or one line `Findings` with only findings under it, and no other line that starts with the word
  "Finding" or "Findings", except one that is only the name of a changed file, or a bullet under
  `Review-rule changes:` that starts with "Findings" and goes on as a sentence), or another line
  names a rule that blocks as `[<Name>]`; when the reviewer did not read everything; or when its log
  names another model than its own in `REVIEWERS`, because Claude Code can move a request to another
  one by itself, and then there is no resume either: `run` again, and post nothing. Otherwise CLEAR.
  The script checks a grade only against the rule the finding names, not whether it names the right
  one. So before `post`, the review thread reads both reports whole, and every finding that says
  `[none]` or names the rule "Shared review script" in every round of `record.md`, and uses `block`
  (below) when one breaks a rule that blocks. What was read is taken from the reviewer's own log
  (`stream.jsonl`), not from its report: the results of its Read calls must hold every line of the
  diff, of `main`'s `REVIEW.md` and of each changed file (`main`'s copy of a deleted file). A run of
  bytes that are not UTF-8 counts as one character, and a NUL as a space. A symlink or a submodule
  is read in the diff, and an image counts when Read returned it as one. Any other file that Read
  does not return line by line, such as an archive, a PDF or a notebook, keeps the review
  INCOMPLETE, and so does a single line longer than the reviewer's context. Recorded run data is
  read in full too, so a PR that adds it holds at most 10 runs (about 30 files), as text with lines
  of at most 2,000 characters, because the reviewer's tool may cut longer ones:
  `recordings.py fold <block folder>` breaks them without loss. A larger block is archived, and the PR holds only its
  manifest and summary ([Archived recordings](#archived-recordings)). When the review thread itself
  finds a 🔴 that a report misses or grades lower, it records that with `block <dir> "<reason>"`. In
  that clone the verdict of that commit is then BLOCKING, whatever a later run or a recheck says, in
  a new folder too.
- **A finding that seems wrong (`recheck`).** The author of the change may hold that a blocking
  finding is wrong. For a PR from outside, the thread that takes it through this gate may. It names
  the finding to the review thread, without its reasons, and the review thread runs
  `recheck <dir> <finding>` with the finding's name from `verdict`, such as `opus-1`. Two judges,
  new sessions on the reviewers' two models with the reviewers' limits, read the code for it side by
  side. They get the words of the finding, and not who wrote it, that somebody doubts it, or each
  other's answer. Each says that it is right, false, or true but not blocking. The finding is lifted
  only when both answered and neither says that it is right. An answer that lifts counts only in its
  fixed form, and when that judge's own Read calls returned the lines it names. A judge that failed
  or ran on another model gave no answer, and only that one runs again. A finding with two answers
  does not go to the judges again in that review. The same defect in both reports is two findings,
  and each goes to the judges on its own. Run one `recheck` at a time in a folder, and no `run`
  beside it.
  - Only a finding that the script lists as blocking can be lifted: a 🔴, or one graded too low. A
    `block` stays over every lift.
  - When every blocking finding of a report is lifted, the report counts as CLEAR if its one verdict
    line fits, `Verdict: BLOCKING (n 🔴)` with the number of 🔴 that the script found, or
    `Verdict: CLEAR` when it found none, and if no 🔴 stands anywhere else in it. Otherwise it stays BLOCKING,
    and the way on is a review in a new folder from `prepare`, unless a finding of the other report
    still blocks or a `block` stands. `verdict` names the way on. After a lift the review thread
    reads that report again before `post`, and uses `block` when anything else in it says that the
    change must not merge.
  - When the rest of a report that would count as CLEAR is not complete, it is INCOMPLETE, or stays
    BLOCKING when it has other words about a verdict. An INCOMPLETE one goes on in its session at
    once, at most two resumes. If that does not complete it, `run` starts the reviewer again, as
    after any INCOMPLETE report, and `record.md` keeps the earlier one. Neither happens while a
    `block` stands. In the new report a finding in the same words stays lifted; in other words it is
    a new one.
  - `record.md` keeps the finding and both answers. The public comment stays the same. The verdict
    comment on the PR says that a finding was lifted only when that finding may be public; otherwise
    it says nothing about it.
- **On CLEAR (`post`)**, one comment goes on the open PR or, for a PR that is not open yet, on a
  new issue with its title and description. A PR that was opened after `prepare` must have the
  title and description the reviewer read, or nothing is posted. The comment is exactly the line
  below and then the marker `<!-- independent-review: CLEAR <full head sha> -->`, alone on the
  last line before Claude Code's comment footer. It never holds findings or any other text: the
  script writes it all from fixed text and the commit id, compares it with the line below before
  posting, and reads GitHub's copy back. If that copy says anything else, the script deletes the
  comment, re-runs `review-gate` and fails, so no marker stays that failed its check.

  > Checked: the diff against `main` and every changed file in full, under `REVIEW.md` from
  > `main`.

  Each part of the line has its check under Verdict above, and nothing goes into it without one.
  It says that the text reached the reviewer, not how well the reviewer judged it. For a
  submodule, "in full" means the commit it moves to, not the contents of that repository; the
  report says so.

- **On BLOCKING**, nothing is posted. If an earlier review left a CLEAR comment for the same
  commit, `revoke <dir>` deletes it and re-runs the PR's `review-gate` job, because a check
  keeps its result until it runs again. When the blocked commit only merges `main` into a CLEAR
  one, `revoke` deletes the comment of that one.
- **In both cases** the session keeps `record.md` (every round's full report, what was read, the
  head commit and the session ids) and each `stream.jsonl` privately, and sends the author
  every finding, also one that a later round dropped. For a PR written elsewhere, such
  as Dependabot's or an outside contributor's, the full report goes to the session that takes it
  through this merge gate, never to GitHub. Fix every 🔴 that was not lifted by a recheck. A 🔴 in
  an unchanged copy of the shared review script or its test is corrected in the shared version, and
  the pull request waits for the new copy. Fix or answer each 🟡; send each 🟣 to the backlog.
- **The gate.** The `review-gate` job of `ci.yml` passes only when a PR comment by
  `pedro-angel`, posted through the Claude GitHub App, has that marker for the exact head commit
  alone on its last line, or when the head only merges `main` into such a commit. It removes
  Claude Code's footer once before it looks. It proves the account, the app and the commit. It
  does not prove which Claude session posted the comment, that a review ran, or that the
  comment was not edited. Only the review session writes the marker: the author of a change
  never writes, adds or quotes it.
- **Re-runs.** After a review, re-run only `review-gate` (`rerun <dir>`), which re-runs `ci` with
  it. Never re-run all failed jobs: a real failure would be retried as if it were the gate.
- **Review rules** are `REVIEW.md`, this "Merging a PR" section, the "Public text and security
  issues" section below, `.claude/agents/pr-reviewer.md`, `scripts/independent-review.sh` (the
  pre-push hook included), and the review's parts of `ci.yml`: its workflow-level keys (`on`,
  `env`, `defaults`, `permissions`, `concurrency`) and the jobs `review-gate` and `ci`. A PR runs
  its own copy of `ci.yml`, so a PR that changes those parts is checked by its changed copy; the
  review judges the change by `main`'s rules. A PR that changes any review rule lists each
  change in its description, in words that are safe in public, and needs the maintainer's
  explicit approval of those changes before it merges.

### Archived recordings

A block of more than 10 runs goes on a GitHub release as one file, and the PR holds two text files
for it: `recording.json`, the manifest with the file's SHA-256, and `SUMMARY.md` (D73). The review
reads these two and **not the raw runs**: only `scripts/experiment/recordings.py` checks those, in
`pack` before the upload and in the `recordings` job of `ci.yml` after it. It checks that the
published numbers follow from the archived runs, not that the runs took place or that a task
passed.

- **Record with throwaway credentials only**: a stack started for the recording and destroyed
  after it, whose keys are revoked after the run. Pack before that, because `pack` looks for the
  value of the runs' key.
- **The script refuses every JSON key that is not in `scripts/experiment/recording_keys.json`**,
  and text under a key that this file does not list under `text`. Add a key only when its name does
  not stand for a credential or for a person or account, and add it under `no_text` unless a run
  needs text there.
- **The keys under `text` hold what the model, the tools and Kibana wrote** (`text`, `content`,
  `result`, `value`), and a recording is useless without them. Their text is searched for known
  forms of credentials, e-mail addresses and home folders, and by `pack` also for the value of
  every credential in the shell and of the runs' key; a working folder (`cwd`) has to be the
  harness's temporary one. This is a search, not a reading: it comes in addition to throwaway
  credentials and Kibana's sample data, never instead of them.
- **The maintainer publishes the release by hand**, after the review is CLEAR and before the push:
  `pack` prints the two commands. No workflow and no stored credential may create a release for a
  recording. Then run `make recordings-check` and push.
- **`make dod` refuses a manifest whose archive nobody has** (`recordings_checked`, a fast check).
  The review comes before the release, so until then run it with `KIBANA_MCP_DOD_RECORDINGS` set to
  the folder that `pack` wrote the archive to: a copy there is checked instead of the published
  file, and the GO line says so. CI and `make recordings-check` accept the published file only.
- **The same check refuses run data that a change adds or edits with a line over 2,000
  characters, or that is not text**: a manifest, a summary and runs held as text. Files that the
  change does not touch are not looked at.
- **A change to the script, the summary's format or `parse_stream` keeps published archives
  valid**, because the job then checks all of them. Do not change what a metric means: give it a
  new name. When the format of the manifest or the summary changes, run `recordings.py rewrite`
  for each recording in the same PR.

The steps are in [docs/e2e-setup.md](docs/e2e-setup.md#archiving-a-large-block-of-recorded-runs).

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
  made there passes this merge gate by hand (`make dod`, and both reviewers run on an
  export of the fix, since `scripts/independent-review.sh` reads this repository only) before
  the maintainer merges it.
- **In CI, workflows or the development process:** an ordinary pull request through this merge
  gate, with neutral text, for example "the release workflow pins the version of its build
  tools".
- The public review comment never holds findings ("The independent review" above), and no other
  public text mentions one about an open weakness: no file, severity, count or note that
  something was left out. While such a finding blocks a commit, nothing public is posted about
  the review of that commit.
