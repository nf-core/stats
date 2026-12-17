#!/bin/bash
# Claude Code SessionStart hook.
#
# Every session (local and cloud): load mise's tools and [env] into each Bash
# command, as https://mise.jdx.dev/agents.html recommends. `mise hook-env`
# re-evaluates per command, so tools and env vars follow `cd`, and plain commands
# such as `uv run nf_core_stats ...` see DESTINATION__DUCKDB__CREDENTIALS, not only
# `mise run` tasks.
#
# Cloud sessions only: install mise, the locked toolchain and the dependencies so
# `mise run verify` works from the first prompt. Local sessions keep the tools you
# installed, and an untrusted mise.toml stays untrusted.
set -euo pipefail

cd "${CLAUDE_PROJECT_DIR:-.}"
export PATH="$HOME/.local/bin:$PATH"

if [ "${CLAUDE_CODE_REMOTE:-}" = "true" ]; then
  if ! command -v mise >/dev/null; then
    curl -fsSL https://mise.run | MISE_INSTALL_PATH="$HOME/.local/bin/mise" sh
  fi
  mise trust --quiet mise.toml
  # --locked: download exactly what mise.lock pins, as CI does.
  mise install --quiet --locked
fi

mise_bin="$(command -v mise || true)"
if [ -z "$mise_bin" ]; then
  echo "mise not found: install it (https://mise.jdx.dev) and run 'mise install'" >&2
  exit 0
fi

# Only when mise.toml loads (trusted, tools resolvable), so a local checkout that
# you haven't trusted doesn't print an error on every command.
if [ -n "${CLAUDE_ENV_FILE:-}" ] && "$mise_bin" env -q >/dev/null 2>&1; then
  echo "eval \"\$('$mise_bin' hook-env -s bash -q)\"" >>"$CLAUDE_ENV_FILE"
fi

[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0

# npm: clean install (npm install would rewrite the lockfile) only when the lockfile, mise.toml or this script changed.
hashes=node_modules/.session-start.sha256
if ! sha256sum --check --status "$hashes" 2>/dev/null; then
  rm -f "$hashes"
  mise exec -- npm ci --no-audit --no-fund
  sha256sum .claude/hooks/session-start.sh mise.toml mise.lock package.json package-lock.json >"$hashes"
fi

# Python: uv sync is a no-op when pipeline/.venv already matches uv.lock.
mise exec -- uv sync --project pipeline --locked --quiet

# Pre-commit hook environments (prettier, mypy) so the first `mise run lint` is fast.
mise exec -- prek install-hooks >/dev/null
