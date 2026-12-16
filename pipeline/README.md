# nf-core Stats DLT Pipeline

This directory contains a DLT (Data Load Tool) pipeline that replaces the old PHP scripts for collecting GitHub statistics for nf-core repositories.

## Features

The pipeline will:

1. Collect all statistics from the nf-core organization
2. Store the data in a DuckDB database
3. Use merge strategy to handle incremental updates
4. Automatically handle rate limiting with retries and fail-fast when exhausted
5. Process resources in order from least to most API-intensive

## Setup

All dependencies are declared in `pyproject.toml` and `uv.lock`.
To setup the virtual environment, execute

```bash
uv sync
```

in the `pipeline` directory.

## Configuration

The pipeline relies on the following environment variables for retrieving secrets and
configuration. These are "magic" environment variables that are interpreted by `dlt` to
set its configuration. You could also use a `secrets.toml` file instead. For more details,
refor to the [credentials](https://dlthub.com/docs/general-usage/credentials/setup) page.

```bash
# github token
# requires `repo`, `public_repo`, and `read:org` permissions
SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN
SOURCES__SLACK_PIPELINE__SLACK__API_TOKEN                             # slack token

# For motherduck destination
DESTINATION__MOTHERDUCK__CREDENTIALS__DATABASE="nf_core_stats_bot"    # motherduck database name
DESTINATION__MOTHERDUCK__CREDENTIALS__PASSWORD                        # motherduck token

# Alternatively, use a local duckdb database for development.
# Use an absolute path: a relative one is resolved against the working directory.
# `mise run` sets this for you, see mise.toml.
DESTINATION__DUCKDB__CREDENTIALS="$PWD/nf_core_stats_bot.duckdb"
```

The `newsletter` pipeline (subscriber counts) reads the AWS SES contact list
via `boto3`, so it uses standard AWS credentials from the environment rather than
a `dlt` secret. In GitHub Actions these come from OIDC role assumption
(`secrets.AWS_ROLE_ARN`); locally, set the usual AWS variables:

```bash
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
# region is hard-coded to eu-west-1 to match the nf-core/newsletter list
```

The credentials need `ses:ListContacts` on the `nf-core-newsletter` contact list.

To load them from 1Password, copy `../.env.example` to `../.env` and run commands through
`op run --account nf-core --env-file ../.env -- ...` (see the root `AGENTS.md`), or use direnv
with `.envrc`.

## Usage

The data loading pipeline is executed on github actions, triggered by a nightly cronjob.
See `.github/workflows/run_pipelines.yml` for more details.

To manually run the pipeline in development mode, run the pipelines with `uv`. The pipelines
are organized as subcommands of the `nf_core_stats` binary:

```bash
uv run nf_core_stats --help
```

For example, you can run

```bash
uv run nf_core_stats github --destination duckdb
```

For the `github` pipeline, it is possible to only fetch selected resources for testing purposes via the `--resources`
flag. For the full command line interface, run

```bash
uv run nf_core_stats github --help
```

## Database Structure

### Database Hierarchy

1. **Database**: The highest level container that holds all your data. Think of it as a complete application's worth of data.

2. **Schema**: A logical grouping of tables within a database. Like folders to organize your tables.

3. **Table**: The actual structure that holds your data in rows and columns.

### Recommended Structure

```console
Database: nf_core_stats
│
├── Schema: github
│   ├── Table: traffic_stats
│   │   └── (views, clones, timestamps per pipeline)
│   ├── Table: contributor_stats
│   │   └── (commits, additions, deletions per author/week)
│   ├── Table: issue_stats
│   │   └── (issues and PRs details)
│   └── Table: workflow_runs
│       └── (completed GitHub Actions runs)
│
├── Schema: slack
│   └── Table: workspace_stats
│       └── (user counts, activity metrics)
│
├── Schema: citations
│   ├── Table: pipeline_citations
│   │   └── (Semantic Scholar counts for each pipeline's manifest DOI)
│   ├── Table: publications
│   │   └── (papers on nf-co.re/publications, with OpenAlex metadata)
│   ├── Table: publication_pipelines
│   ├── Table: publication_citations_by_year
│   └── Table: publication_citation_snapshots
│
├── Schema: newsletter
│   └── Table: subscriber_stats
│       └── (newsletter subscriber counts: subscribed, pending, unsubscribed)
│
└── Schema: twitter
    └── Table: account_stats
        └── (historical account metrics)
```

### Why this structure?

1. **Single Database**: Yes, keep everything in one database (`nf_core_stats_bot`) as it's all related to nf-core statistics.

2. **Separate Schemas**: Using different schemas for each data source (GitHub, Slack, etc.) is good practice because:
   - Provides logical separation of concerns
   - Makes permissions management easier
   - Helps avoid naming conflicts
   - Makes it clear where data comes from

3. **Clear Table Names**: Each table has a specific purpose and the hierarchy makes it obvious where to find data.

## Data Schema

### Traffic Stats

- `pipeline_name`: Repository name
- `timestamp`: Time of the stat collection
- `views`: Number of views
- `views_uniques`: Number of unique viewers
- `clones`: Number of clones
- `clones_uniques`: Number of unique cloners

**Note**: Traffic stats are optimized to reduce API burden by only collecting data for:

- Repositories updated in the last 6 months (non-archived)
- Top repositories by star count (configurable limit, default 50)

### Contributor Stats

- `pipeline_name`: Repository name
- `author`: GitHub username of contributor
- `avatar_url`: URL to contributor's avatar
- `week_date`: Week of contribution (YYYY-MM-DD format)
- `week_additions`: Lines added that week
- `week_deletions`: Lines deleted that week
- `week_commits`: Number of commits that week
- `week_approvals`: Number of approvals that week (currently 0)

### Issue Stats

- `pipeline_name`: Repository name
- `issue_number`: Issue or PR number
- `issue_type`: Either "issue" or "pr"
- `state`: Issue state (open/closed)
- `created_by`: Username of creator
- `created_at`: Creation timestamp
- `updated_at`: Last update timestamp
- `closed_at`: Closing timestamp (null if still open)
- `closed_wait_seconds`: Time to close in seconds (null if still open)
- `first_response_seconds`: Time to first response from someone other than creator
- `first_responder`: Username of first responder
- `num_comments`: Number of comments
- `html_url`: Link to issue/PR

**Note**: Comment fetching is incremental and only occurs when:

- Rate limit allows (>500 requests remaining)
- Issue has new or changed comments since last run

### Organization Members

- `timestamp`: Time of collection
- `num_members`: Number of organization members

### Commit Stats

- `pipeline_name`: Repository name
- `timestamp`: Week start timestamp
- `number_of_commits`: Number of commits in that week

### Workflow Runs (workflow_runs)

One row per completed GitHub Actions workflow run in each non-archived repository. GitHub has
no API for the organisation's Actions usage metrics, so this is built from the runs list. The
first run backfills 30 days. Later runs re-read from two days before the last covered day, so
runs that were still going are picked up; the merge on `id` keeps a run's latest attempt. On a
rate limit it stops early and loads what it read; the least recently covered repositories go
first next time.

- `id`: run id (primary key)
- `repo`: repository name
- `workflow_id`, `workflow_name`, `workflow_path`: the workflow
- `event`: trigger (`push`, `pull_request`, `schedule`, ...)
- `head_branch`: branch the run ran on
- `conclusion`: `success`, `failure`, `cancelled`, `skipped`, ...
- `run_number`, `run_attempt`: run counter and attempt of the stored row
- `created_at`, `run_started_at`, `updated_at`: timestamps
- `duration_seconds`: wall-clock time from `run_started_at` to `updated_at`. This is not billed
  minutes, which sum the run's jobs (parallel matrix jobs count once each there).

### Pipeline Information (nfcore_pipelines)

- `name`: Repository name
- `description`: Repository description
- `gh_created_at`: GitHub creation timestamp
- `gh_updated_at`: GitHub last update timestamp
- `gh_pushed_at`: GitHub last push timestamp
- `stargazers_count`: Number of stars
- `watchers_count`: Number of watchers
- `forks_count`: Number of forks
- `open_issues_count`: Number of open issues
- `topics`: List of repository topics
- `default_branch`: Default branch name
- `archived`: Whether repository is archived
- `last_release_date`: Date of latest release (null if no releases)
- `category`: "pipeline" for nf-core pipelines, "core" for other repositories

### Publications (citations schema)

`nf_core_stats citations --resources publications` reads the publication list on
[nf-co.re/publications](https://nf-co.re/publications) (the `publications.mdx` file in
nf-core/website) and looks each DOI up in [OpenAlex](https://openalex.org). It needs no token.

OpenAlex merges a preprint into its published version, so a preprint DOI and its journal DOI
can share one `openalex_id`. Count distinct `openalex_id` values, not DOIs, to avoid counting
a paper twice.

`publications` (one row per DOI listed on the page):

- `doi`: lower-case DOI, as listed on the page
- `title`: OpenAlex title, or the page's title when OpenAlex has no record
- `section`: page heading the DOI is under (`The nf-core project`, `Nextflow`, `Nextflow ecosystem`, `Pipeline publications`)
- `publication_date`, `publication_year`, `journal`, `type`: from OpenAlex
- `cited_by_count`: OpenAlex citation count on `updated_at`
- `openalex_id`: OpenAlex work id, null when OpenAlex has no record
- `updated_at`: date of the run

`publication_pipelines`: `doi`, `pipeline` (without the `nf-core/` prefix), one row per pipeline heading the DOI appears under.

`publication_citations_by_year`: `doi`, `year`, `cited_by_count` (citations received in that year, from OpenAlex `counts_by_year`, which covers the last ten years).

`publication_citation_snapshots`: `doi`, `date`, `cited_by_count`, one row per DOI per run, to chart growth between yearly totals.
