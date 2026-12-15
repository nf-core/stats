#!/bin/bash
# Claude Code cloud sessions: install the mise toolchain and the project's
# dependencies so `mise run verify` works from the first prompt.
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-.}"

export PATH="$HOME/.local/bin:$PATH"
if ! command -v mise >/dev/null; then
  curl -fsSL https://mise.run | MISE_INSTALL_PATH="$HOME/.local/bin/mise" sh
fi
mise trust --quiet mise.toml
mise install --quiet

# Put mise's tools (node 24 with npm 11, uv, prek) ahead of the image's for the session.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  {
    echo "export PATH=\"$HOME/.local/bin:$HOME/.local/share/mise/shims:\$PATH\""
  } >>"$CLAUDE_ENV_FILE"
fi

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
