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
`op run --account nf-core.1password.eu --env-file ../.env -- ...` (see the root `AGENTS.md`), or use direnv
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

## Data schema

Every pipeline writes to the MotherDuck database `nf_core_stats_bot`, one schema per
source (`github`, `slack`, `newsletter`, `citations`). Tables, column types, primary keys
and write modes are in [`docs/database-schemas.md`](../docs/database-schemas.md).
