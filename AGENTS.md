# AGENTS.md

The nf-core stats dashboard (<https://stats.nf-co.re>). Two parts:

1. dlt pipelines in `pipeline/` collect data from GitHub, Slack, Semantic Scholar
   (citations) and AWS SES (newsletter). See `pipeline/AGENTS.md`.
2. An [Evidence](https://evidence.dev) dashboard at the repo root: markdown pages in
   `pages/` with SQL in `sources/nfcore_db/` and `queries/`.

Data flows pipelines → MotherDuck database `nf_core_stats_bot` → Evidence → a static site
on Cloudflare Workers. Daily, `Run All Pipelines` refreshes MotherDuck (monitored with
runitor/healthchecks.io), then `Deploy to Cloudflare` rebuilds the site. More detail:
`docs/architecture.md`.

Tables, by dlt schema: `github.{nfcore_pipelines, org_members, commit_stats, traffic_stats,
issue_stats, contributor_stats, modules_container_conversion, pr_reviews, workflow_runs}`,
`slack.workspace_stats`, `newsletter.subscriber_stats`, `citations.{pipeline_citations,
publications, publication_pipelines, publication_citations_by_year,
publication_citation_snapshots}`, and the legacy
`twitter.account_stats`. Columns, types and keys: `docs/database-schemas.md`.

## Setup, check, ship

[mise](https://mise.jdx.dev) pins the toolchain (Node 24 with npm 11, uv, prek) and holds
every task. Python comes from uv, via `pipeline/.python-version`.

```bash
mise install          # toolchain
mise run setup        # npm ci + uv sync --locked
mise run verify       # run this before every push
```

`mise tasks` lists the rest: `lint`, `test`, `build`, `sources`, `dev`, `lock`,
`pipeline:smoke`, `pipeline:reset`, `verify:op`.

For a tighter loop while you work, run the one check that covers your change, then
`mise run verify` before you push. Arguments after `--` go to the underlying command:

| You changed                  | Fast check                                                   |
| ---------------------------- | ------------------------------------------------------------ |
| Python in `pipeline/`        | `mise run test -- -k <name>`, then `mise run lint`           |
| A SQL file in `sources/`     | `mise run sources -- --queries nfcore_db.<file>` (live data) |
| A page, component or query   | `mise run build`                                             |
| Anything (formatting, types) | `mise run lint` (about 3 s once hooks are installed)         |

`mise run verify` runs lint (all pre-commit hooks via prek), the pipeline tests and the
dashboard build. It needs no secrets. When `EVIDENCE_SOURCE__nfcore_db__token` is set it
also runs `npm run sources:strict` against live MotherDuck, and when it is not, it says so in
its summary. Say which of the two you ran when you report a result.

CI uses the same toolchain: every workflow installs it with `jdx/mise-action` from
`mise.toml` and `mise.lock`, and the `Verify` workflow runs `mise run verify`. Don't add
`setup-node`, `setup-uv`, nvm or fnm. To change a tool version, edit `[tools]` and run
`mise run lock`.

Claude Code runs `.claude/hooks/session-start.sh` at session start. In every session it
loads mise's tools and `[env]` into each Bash command with `mise hook-env` (see
[mise for agents](https://mise.jdx.dev/agents.html)), so plain `node`, `uv` and
`nf_core_stats` commands get the pinned versions and `DESTINATION__DUCKDB__CREDENTIALS`.
Locally it does this only once you have run `mise trust`. In cloud sessions it also installs
mise, the locked toolchain and the dependencies, so `mise run verify` works from the first
prompt. `.claude/settings.json` allows the no-secret checks (`lint`, `test`, `build`,
`verify`) without a permission prompt. Other agents: run `mise install`, then wrap commands
in `mise exec --` or put the same `hook-env` line in whatever the agent sources before each
command.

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

CI secrets (GitHub Actions): `GH_TOKEN_STATS_PAGE`, `SLACK_USER_TOKEN`, `MOTHERDUCK_TOKEN`
(pipelines write with it; Check Sources, Verify and deploy read), `AWS_ROLE_ARN` (OIDC role
with `ses:ListContacts`, newsletter only), `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
(deploy the Worker in `wrangler.jsonc`).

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
- `main` needs one approving review from someone other than the PR author
  (CODEOWNERS: `@nf-core/infrastructure`).

## Agent skills

- Issue tracker: GitHub Issues on `nf-core/stats` via `gh`, including rate-limit etiquette.
  See `docs/agents/issue-tracker.md`.
- Triage labels: the five default roles. See `docs/agents/triage-labels.md`.
- Domain docs: single context, `CONTEXT.md` + `docs/adr/` at the root (not written yet).
  See `docs/agents/domain.md`.
