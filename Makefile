# Development facade for mcp-for-kibana — thin, self-documenting delegation to the
# repo's scripts and gates. Logic lives in scripts/; recipes stay one-liners.
# Facade design tracked in issue #14.
# GNU Make 3.81 compatible. .NOTPARALLEL: facade targets mutate shared state
# (elastic-start-local/.env.seed, the smoke container) — do not run test-contract and the
# test-e2e* tiers concurrently. Target names follow the shared cross-repo vocabulary, checked by
# the vocabulary-conformance hook pinned in .pre-commit-config.yaml (the name
# manifest ships with the hook; nothing is vendored here).

.DEFAULT_GOAL := help
.NOTPARALLEL:

# --- Setup --------------------------------------------------------------

# Claude Project threads skip the SessionStart hook (scripts/cloud-session-start.sh) that
# runs `make setup`, so nothing may depend on it having run. `uv run` builds .venv on
# first use, and the scripts that need Docker start it (scripts/docker-up.sh). What is
# left is the git hooks: the leaves below install them on first use, keyed on the
# commit-msg hook file, so a thread's first commit is checked like any other. Not in
# GitHub Actions, where the workflows run the hooks themselves and a checkout never
# commits. One command string for both entry points, and no `$(MAKE) setup`, because the
# vocabulary hook refuses recursive make. Also skipped outside a git checkout (a ZIP or
# `git archive` export) and when `core.hooksPath` is set, where `pre-commit install`
# refuses: there the hooks are the developer's to manage, and no tool target may fail on it.
HOOKS_INSTALL = uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
COMMIT_HOOKS := $(if $(GITHUB_ACTIONS)$(shell git config --get core.hooksPath 2>/dev/null),,$(addsuffix /commit-msg,$(shell git rev-parse --git-path hooks 2>/dev/null)))
# The pre-push hook (AGENTS.md, "Merging a PR") runs the review script, not pre-commit,
# which checks only the first branch of a push. Installing it needs only git and is quick, so
# it runs every time and repairs a missing or old hook. The script itself skips a clone
# of a fork, a set `core.hooksPath` and another tool's hook.
PUSH_HOOK := $(if $(GITHUB_ACTIONS),,git-hooks)
# What every target that commits, tests or pushes needs first.
GIT_HOOKS := $(COMMIT_HOOKS) $(PUSH_HOOK)

.PHONY: setup
setup: | $(PUSH_HOOK) ## Install dev env: uv sync + git hooks (re-run after uv sync replaces .venv)
	uv sync --group docs
	$(HOOKS_INSTALL)
	@command -v jq >/dev/null || echo "make setup: install jq, which the unit tests and the pre-push hook need (apt-get install jq, brew install jq)"
	@git --attr-source=HEAD version >/dev/null 2>&1 || echo "make setup: install git 2.41 or newer, which the unit tests and the review script need (this is $$(git version))"

.PHONY: git-hooks
git-hooks:
	@scripts/independent-review.sh install-hook

# Not a phony target: it exists exactly when the hooks are installed.
$(COMMIT_HOOKS):
	$(HOOKS_INSTALL)

# --- Local test stack (docker) -------------------------------------------

.PHONY: stack-start
stack-start: ## Start the local dev stack: ES + Kibana + the APM/OTEL telemetry backend (idempotent; needs docker). Tests keep the lean path via scripts/stack.sh up
	KIBANA_MCP_STACK_APM=1 scripts/stack.sh up

.PHONY: stack-seed
stack-seed: ## Load sample data; mint an API key only if the current one is invalid
	scripts/stack.sh seed

.PHONY: stack-status
stack-status: ## Show stack container status (docker compose ps)
	scripts/stack.sh status

.PHONY: stack-env
stack-env: ## Print the seed creds (INCLUDING the API key); .env.local's token stays hidden
	scripts/stack.sh env

.PHONY: stack-stop
stack-stop: ## Stop the stack but keep volumes (non-destructive; restart with stack-start)
	scripts/stack.sh stop

.PHONY: stack-destroy
stack-destroy: ## DESTRUCTIVE: stop stack, delete volumes and elastic-start-local/.env.seed (user config in .env.local survives)
	scripts/stack.sh down

# --- Tests ----------------------------------------------------------------

.PHONY: test
test: | $(GIT_HOOKS) ## Run unit tests with coverage (no stack; fail_under lives in pyproject [tool.coverage.report])
	uv run pytest -q --cov=kibana_mcp --cov-report=term-missing

.PHONY: test-contract
test-contract: | $(GIT_HOOKS) ## Run contract tests (starts and seeds the stack itself)
	scripts/stack.sh up && scripts/stack.sh seed && uv run pytest -m contract -q

.PHONY: test-contract-ci
test-contract-ci: | $(GIT_HOOKS) ## Contract tests against an ALREADY-provisioned stack (no stack-start). CI's contract job now certifies via the DoD gate (.github/dod/ci-contract.config), which runs this same pytest selection.
	uv run pytest -m contract -q

.PHONY: test-e2e
test-e2e: | $(GIT_HOOKS) ## Live-model tier: Claude via `claude -p`, only this server's tools, runs the tasks in scripts/experiment/CLAUDE_E2E.md (needs Claude sign-in; model/runs/budget via CLAUDE_E2E_* — see docs/e2e-setup.md)
	scripts/stack.sh up && scripts/stack.sh seed && uv run pytest -m e2e_claude -q

.PHONY: test-e2e-local
test-e2e-local: | $(GIT_HOOKS) ## Live-model tier on a small local model in LM Studio (LMSTUDIO_MODEL required — see docs/e2e-setup.md)
	scripts/stack.sh up && scripts/stack.sh seed && uv run pytest -m e2e -q

.PHONY: test-e2e-replay
test-e2e-replay: | $(GIT_HOOKS) ## Replay the RECORDED real-model turns (every toolbox) through a real MCP client (stack only — no LLM, so this one runs in CI)
	scripts/stack.sh up && scripts/stack.sh seed && uv run pytest -m e2e_replay -q

.PHONY: streams-ephemeral
streams-ephemeral: | $(GIT_HOOKS) ## Certify streams disable/enable on an isolated ephemeral stack (up -> pytest -m ephemeral -> down); part of the DoD gate
	scripts/ephemeral_stack.sh

.PHONY: streams-ephemeral-clean
streams-ephemeral-clean: ## Force-remove a leaked ephemeral stack (project mcp-for-kibana-ephemeral)
	cd elastic-start-local && docker compose -p mcp-for-kibana-ephemeral down -v --remove-orphans || true

.PHONY: fleet-ephemeral
fleet-ephemeral: | $(GIT_HOOKS) ## Battle-test fleet agent-lifecycle tools on an isolated 2-agent ephemeral stack (up -> pytest -m fleet_ephemeral -> down); stop the dev stack first
	scripts/fleet_ephemeral.sh

.PHONY: fleet-ephemeral-clean
fleet-ephemeral-clean: ## Force-remove a leaked fleet-ephemeral stack (project mcp-for-kibana-fleet-ephemeral)
	cd elastic-start-local && docker compose -p mcp-for-kibana-fleet-ephemeral down -v --remove-orphans || true

.PHONY: fleet-unaware-ephemeral
fleet-unaware-ephemeral: | $(GIT_HOOKS) ## Certify uninstall_package's awareness-off guards on an isolated Fleet stack with space awareness OFF (up -> pytest -m fleet_unaware -> down); stop the dev stack first
	scripts/fleet_unaware_ephemeral.sh

.PHONY: fleet-unaware-ephemeral-clean
fleet-unaware-ephemeral-clean: ## Force-remove a leaked fleet-unaware stack (project mcp-for-kibana-fleet-unaware)
	cd elastic-start-local && docker compose -p mcp-for-kibana-fleet-unaware down -v --remove-orphans || true

.PHONY: recordings-check
recordings-check: ## Check the archived recordings this branch changes against their published release files (downloads them)
	uv run python scripts/experiment/recordings.py check --changed-since "$$(git merge-base origin/main HEAD)"

# --- Code quality ----------------------------------------------------------

.PHONY: hooks
hooks: | $(GIT_HOOKS) ## Run all configured commit hooks against all files
	uv run pre-commit run --all-files

.PHONY: types
types: | $(GIT_HOOKS) ## Type-check the package with mypy (strict; config in pyproject [tool.mypy])
	uv run mypy

.PHONY: lint
lint: types ## Static analysis: ruff + mypy + import contracts (security scans live in audit/sast)
	uv run ruff check
	uv run lint-imports

.PHONY: audit
audit: | $(GIT_HOOKS) ## Audit dependencies for known vulnerabilities (pip-audit)
	uv run pip-audit

.PHONY: sast
sast: | $(GIT_HOOKS) ## Static security scan of src/ (bandit, medium+ severity)
	uv run bandit -r src/ -ll -q

.PHONY: check
check: hooks lint audit sast test docs ## Local PR gate: hooks+lint+audit+sast+unit+docs (the vocabulary floor)

# --- Docs -------------------------------------------------------------------

.PHONY: docs
docs: | $(GIT_HOOKS) ## Build the docs site with Sphinx (strict — warnings fail)
	uv run --group docs sphinx-build -W --keep-going -q -b dirhtml -d build/doctrees docs site

.PHONY: docs-serve
docs-serve: ## Serve the docs site locally with live reload
	uv run --group docs sphinx-autobuild docs site

# --- Gates & artifact ---------------------------------------------------------

.PHONY: dod
dod: | $(GIT_HOOKS) ## Run the Definition-of-Done gate (GO/NO-GO over dod.config)
	scripts/checks/definition-of-done.sh

.PHONY: build
build: | $(GIT_HOOKS) ## Build the Docker image and smoke-test it (SMOKE_PORT overrides 18300)
	scripts/checks/image-build.sh mcp-for-kibana:dev
	scripts/checks/image-smoke.sh mcp-for-kibana:dev

.PHONY: package
package: | $(GIT_HOOKS) ## Build the wheel and smoke-test it from outside the repo
	scripts/checks/wheel-smoke.sh

# --- Cleanup ------------------------------------------------------------------

.PHONY: clean
clean: ## Remove build/test caches (never .venv or elastic-start-local/.env.seed)
	rm -rf site .pytest_cache .ruff_cache .import_linter_cache .mypy_cache dist
	find src tests docs -name __pycache__ -type d -prune -exec rm -rf {} +

.PHONY: clean-all
clean-all: clean ## DESTRUCTIVE: clean plus the .venv setup created (never the stack or elastic-start-local/.env.seed)
	rm -rf .venv

# --- Help ---------------------------------------------------------------------

.PHONY: help
help: ## Show this help message
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'
