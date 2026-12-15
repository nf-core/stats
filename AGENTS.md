# AGENTS.md

Two parts: an [Evidence](https://evidence.dev) dashboard at the repo root, and dlt data
pipelines in `pipeline/` (see `pipeline/AGENTS.md`). Architecture: `docs/architecture.md`.

## Setup, check, ship

[mise](https://mise.jdx.dev) pins the toolchain (Node 24 with npm 11, uv, prek) and holds
every task. Python comes from uv, via `pipeline/.python-version`.

```bash
mise install          # toolchain
mise run setup        # npm ci + uv sync --locked
mise run verify       # run this before every push
```

`mise tasks` lists the rest: `lint`, `test`, `build`, `dev`, `lock`, `pipeline:smoke`,
`pipeline:reset`, `verify:op`.

`mise run verify` runs lint (all pre-commit hooks via prek), the pipeline tests and the
dashboard build. It needs no secrets. When `EVIDENCE_SOURCE__nfcore_db__token` is set it
also runs `npm run sources:strict` against live MotherDuck, and when it is not, it says so in
its summary. Say which of the two you ran when you report a result.

CI uses the same toolchain: every workflow installs it with `jdx/mise-action` from
`mise.toml` and `mise.lock`, and the `Verify` workflow runs `mise run verify`. Don't add
`setup-node`, `setup-uv`, nvm or fnm. To change a tool version, edit `[tools]` and run
`mise run lock`.

Claude Code cloud sessions run `.claude/hooks/session-start.sh`, which installs mise, the
toolchain and the dependencies, so `mise run verify` works from the first prompt.

Gotchas that cost earlier agents time:

- Use Node 24 (what mise installs). Its npm 11 is what the lockfile needs: npm 10 fails
  `npm ci`. Node 25 and 26 hang in `build:strict` on macOS.
- `npm run test` / `npm run build` exit 0 even when every query fails for lack of data.
  Only `sources:strict` proves the SQL works.
- Don't commit `package-lock.json` churn from `npm install`. Use `npm ci` unless you are
  changing dependencies.

## Secrets

Never print a secret or commit one. The values live in 1Password (account `nf-core`,
vault `Dev`). Copy `.env.example` to `.env` (gitignored): it holds only `op://`
references, and `op run` resolves them for one command:

```bash
mise run verify:op                                         # verify with live data
op run --account nf-core --env-file .env -- mise run pipeline:smoke
```

Outside `op run`, the pipeline CLI ignores unresolved `op://` values and reports the token as
missing.

| Variable                                      | Used by                                       |
| --------------------------------------------- | --------------------------------------------- |
| `EVIDENCE_SOURCE__nfcore_db__token`           | `sources:strict`, `dev` with data (read-only) |
| `SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN` | `github`, `citations` pipelines               |
| `SOURCES__SLACK_PIPELINE__SLACK__API_TOKEN`   | `slack` pipeline                              |

Running a pipeline needs a real GitHub PAT. In Claude Code cloud sessions, `gh auth token`
returns a session token that GitHub refuses (403) for `orgs/nf-core/repos`.

Pass the MotherDuck token as the env var. Evidence base64-decodes
`sources/nfcore_db/connection.options.yaml`, so a raw token there fails with
"Error parsing connection.options.yaml".

## Pipelines locally

Never write to production MotherDuck from a local run: CI does that on `main`. Use
`--destination duckdb`. mise sets `DESTINATION__DUCKDB__CREDENTIALS` for every task to an
absolute path, `pipeline/nf_core_stats_bot.duckdb`. A relative path writes into whatever
directory the command ran in. The `nf_core_stats_bot` stem makes the `USE nf_core_stats_bot;`
lines in `sources/nfcore_db/*.sql` resolve. `mise run pipeline:reset` deletes the file.

`nf_core_stats --help` works without secrets; running a pipeline needs its token.

To view local pipeline data in the dashboard, temporarily (don't commit it) set
`sources/nfcore_db/connection.yaml` to `type: duckdb` with `options.filename:
../../pipeline/nf_core_stats_bot.duckdb`, then `npm run sources && mise run dev`. Queries
on tables a small run doesn't fill (traffic, issues, contributors, Slack, legacy Twitter) error.
That is expected.

## Shipping

- Branch, commit, open a PR against `main`. CI: `Check Sources` (`sources:strict`, on
  `sources/**` and `package.json`), `Run All Pipelines` (PRs run a 25-repo smoke into DuckDB),
  and the Cloudflare deploy after the daily pipeline run.
- Issues, labels and rate-limit etiquette for `gh`: `docs/agents/`.
