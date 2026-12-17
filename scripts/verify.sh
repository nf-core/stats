#!/usr/bin/env bash
# One command to check a change before pushing: `mise run verify`.
#
# Always runs: lint, pipeline tests, pipeline CLI smoke, dashboard build.
# With EVIDENCE_SOURCE__nfcore_db__token (read-only MotherDuck token) set, it also
# runs `sources:strict`, so a broken SQL source fails here instead of in the deploy.
# Without it, the build passes on empty data, so the summary says what was skipped.
set -euo pipefail
cd "$(dirname "$0")/.."

skipped=()
step() { printf '\n==> %s\n' "$*"; }

step "lint (prek run --all-files)"
prek run --all-files

step "pipeline tests"
uv run --project pipeline pytest pipeline/tests -q

if [ -n "${EVIDENCE_SOURCE__nfcore_db__token:-}" ]; then
  step "dashboard sources (strict, live MotherDuck read)"
  npm run sources:strict
else
  skipped+=("sources:strict: set EVIDENCE_SOURCE__nfcore_db__token (read-only MotherDuck token) to check SQL sources against live data")
fi

step "dashboard build"
npm run build

printf '\n==> verify passed\n'
if [ ${#skipped[@]} -gt 0 ]; then
  printf 'Skipped (the build above ran on empty data):\n'
  printf '  - %s\n' "${skipped[@]}"
fi
