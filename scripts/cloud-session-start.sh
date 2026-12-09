#!/usr/bin/env bash
# cloud-session-start.sh -- SessionStart hook (.claude/settings.json), cloud sessions only.
#
# Brings a fresh session VM up to "can actually work on this repository": a running
# Docker daemon, and the dev environment `make setup` builds.
#
# Claude Project threads do not run this hook (they skip .claude/settings.json hooks), so
# nothing here may be the only way to get either. scripts/docker-up.sh starts the daemon,
# and every script that brings up a stack or builds the image calls it on demand; the
# make targets run their tools through `uv run`, which builds .venv on first use, and the
# git hooks install with the first make target that needs .venv. This hook only does the
# same up front, so a standalone session starts ready. Synchronous on purpose: about a
# minute of session start, and nothing in the session runs before its tools exist.
#
# Local sessions exit at the first line: CLAUDE_CODE_REMOTE is "true" only inside a
# cloud session VM. Ported from the sibling kibana-py repository, where it runs in
# every cloud session.

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

# The repository is wherever this script lives -- not $CLAUDE_PROJECT_DIR, which in a
# session started one level up names the parent directory.
cd "$(dirname "$0")/.." || exit 0

start_docker() {
  # One copy of the logic, shared with the scripts that need Docker.
  bash scripts/docker-up.sh
}

start_dev_environment() {
  # A fresh clone has no .venv; a resumed session may already have one.
  if [ -x .venv/bin/python ]; then
    echo "[cloud-session-start] dev environment already present (.venv)"
    return 0
  fi

  local log=/var/log/mcp-for-kibana-setup.log
  touch "$log" 2>/dev/null || log=/tmp/mcp-for-kibana-setup.log
  echo "[cloud-session-start] building the dev environment (make setup) -- about a minute"
  if make setup >>"$log" 2>&1; then
    echo "[cloud-session-start] dev environment ready (.venv)"
  else
    # Same rule as dockerd: report, never fail the session.
    echo "[cloud-session-start] make setup failed; see $log -- run 'make setup' by hand"
  fi
}

start_docker
start_dev_environment
exit 0
