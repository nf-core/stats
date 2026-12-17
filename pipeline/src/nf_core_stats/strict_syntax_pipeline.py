"""DLT pipeline for Nextflow strict syntax linting across nf-core."""

from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from functools import cache, partial
from typing import Annotated

import dlt

from ._logging import log_pipeline_stats, logger
from .strict_syntax.backfill import load_history_backfill
from .strict_syntax.fetch import fetch_pipelines
from .strict_syntax.git_utils import clone_modules_repo, get_remote_commit_hash
from .strict_syntax.history import create_history_entry
from .strict_syntax.lint import workflow_output_state
from .strict_syntax.modules import lint_components
from .strict_syntax.nextflow import get_nextflow_sha, get_nextflow_version
from .strict_syntax.paths import MODULES_DIR, MODULES_REPO_URL
from .strict_syntax.pipelines import lint_pipelines


def _history_row(
    *,
    component_type: str,
    date: str,
    nextflow_version: str,
    nextflow_sha: str,
    entry: dict,
) -> dict:
    return {
        "date": date,
        "component_type": component_type,
        "nextflow_version": nextflow_version,
        "nextflow_sha": nextflow_sha,
        **entry,
    }


@dlt.resource(
    name="strict_syntax_pipelines",
    write_disposition="replace",
    primary_key=["pipeline_name"],
    # Declared so they exist even when every value is null (e.g. a run where all rows are cached).
    columns={
        "workflow_output_count": {"data_type": "bigint", "nullable": True},
        "publishdir_count": {"data_type": "bigint", "nullable": True},
        "workflow_output_report": {"data_type": "text", "nullable": True},
        "help_output": {"data_type": "text", "nullable": True},
        "lint_output": {"data_type": "text", "nullable": True},
    },
)
def strict_syntax_pipelines_resource(
    collect: Callable[[], list[dict]],
    *,
    nextflow_version: str,
    nextflow_sha: str,
) -> Iterator[dict]:
    now = datetime.now(timezone.utc).isoformat()
    for row in collect():
        yield {
            "pipeline_name": row["name"],
            "full_name": row["full_name"],
            "html_url": row["html_url"],
            "parse_error": row.get("parse_error", False),
            "errors": row.get("errors") if not row.get("parse_error") else None,
            "warnings": row.get("warnings") if not row.get("parse_error") else None,
            "prints_help": row.get("prints_help"),
            "workflow_output": row.get("workflow_output"),
            "publishdir": row.get("publishdir"),
            "workflow_output_state": workflow_output_state(row),
            "workflow_output_count": row.get("workflow_output_count"),
            "publishdir_count": row.get("publishdir_count"),
            "workflow_output_report": row.get("workflow_output_report"),
            "commit_sha": row.get("commit_sha"),
            "nextflow_sha": nextflow_sha,
            "nextflow_version": nextflow_version,
            "lint_output": row.get("lint_output"),
            "help_output": row.get("help_output"),
            "updated_at": now,
        }


@dlt.resource(
    name="strict_syntax_modules",
    write_disposition="replace",
    primary_key=["module_name"],
    # dlt skips a column whose values are all null; the dashboard SQL selects it regardless.
    columns={"commit_sha": {"data_type": "text", "nullable": True}},
)
def strict_syntax_modules_resource(
    collect: Callable[[], list[dict]],
    *,
    nextflow_version: str,
    nextflow_sha: str,
) -> Iterator[dict]:
    now = datetime.now(timezone.utc).isoformat()
    for row in collect():
        yield {
            "module_name": row["name"],
            "html_url": row["html_url"],
            "parse_error": row.get("parse_error", False),
            "errors": row.get("errors") if not row.get("parse_error") else None,
            "warnings": row.get("warnings") if not row.get("parse_error") else None,
            "commit_sha": row["commit_sha"],
            "nextflow_sha": nextflow_sha,
            "nextflow_version": nextflow_version,
            "lint_output": row.get("lint_output"),
            "updated_at": now,
        }


@dlt.resource(
    name="strict_syntax_subworkflows",
    write_disposition="replace",
    primary_key=["subworkflow_name"],
    # dlt skips a column whose values are all null; the dashboard SQL selects it regardless.
    columns={"commit_sha": {"data_type": "text", "nullable": True}},
)
def strict_syntax_subworkflows_resource(
    collect: Callable[[], list[dict]],
    *,
    nextflow_version: str,
    nextflow_sha: str,
) -> Iterator[dict]:
    now = datetime.now(timezone.utc).isoformat()
    for row in collect():
        yield {
            "subworkflow_name": row["name"],
            "html_url": row["html_url"],
            "parse_error": row.get("parse_error", False),
            "errors": row.get("errors") if not row.get("parse_error") else None,
            "warnings": row.get("warnings") if not row.get("parse_error") else None,
            "commit_sha": row["commit_sha"],
            "nextflow_sha": nextflow_sha,
            "nextflow_version": nextflow_version,
            "lint_output": row.get("lint_output"),
            "updated_at": now,
        }


_OPTIONAL_HISTORY_COLUMNS = (
    "total_errors",
    "total_warnings",
    "prints_help_pass",
    "prints_help_fail",
    "workflow_output_pass",
    "workflow_output_warn",
    "workflow_output_error",
)


@dlt.resource(
    name="strict_syntax_history",
    write_disposition="merge",
    primary_key=["date", "component_type"],
    # Backfilled rows from strict-syntax-health often lack these. Declare them so the table has
    # them even when every loaded value is null; the dashboard SQL selects them.
    columns={name: {"data_type": "bigint", "nullable": True} for name in _OPTIONAL_HISTORY_COLUMNS},
)
def strict_syntax_history_resource(history_rows: Iterable[dict]) -> Iterator[dict]:
    yield from history_rows


def _partial(resource, filtered: bool):
    """A filtered run holds only some rows, so merge them instead of replacing the table."""
    if filtered:
        resource.apply_hints(write_disposition="merge")
    return resource


@dlt.source(name="strict_syntax")
def strict_syntax_source(
    *,
    pipelines_filter: list[str] | None = None,
    modules_filter: list[str] | None = None,
    subworkflows_filter: list[str] | None = None,
    skip_pipelines: bool = False,
    skip_modules: bool = False,
    skip_subworkflows: bool = False,
    no_cache: bool = False,
):
    """Collect strict syntax lint results for nf-core pipelines, modules, and subworkflows."""
    nf_version = get_nextflow_version()
    nf_sha = get_nextflow_sha()
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    logger.info("Nextflow version: %s (sha: %s)", nf_version, nf_sha[:8])

    @cache
    def modules_head():
        return get_remote_commit_hash(MODULES_REPO_URL, "refs/heads/master")

    @cache
    def checkout_modules():
        return clone_modules_repo(MODULES_DIR)

    # dlt restores state after source construction. Read and update it during extraction,
    # sharing each result between the detail and history resources in either order.
    @cache
    def collect(kind: str) -> list[dict]:
        state = dlt.current.source_state()
        # Superseded by component_snapshots; it held every module's lint output a second time.
        state.pop("modules_snapshot", None)
        refresh = no_cache or nf_version == "unknown"
        if kind == "pipelines":
            pipelines = fetch_pipelines()
            if pipelines_filter:
                pipelines = [row for row in pipelines if row["name"] in pipelines_filter]
            rows, snapshot = lint_pipelines(
                pipelines,
                snapshot=state.get("pipelines_snapshot", {}),
                nextflow_version=nf_version,
                no_cache=refresh,
            )
            state["pipelines_snapshot"] = snapshot
            return rows

        names = modules_filter if kind == "modules" else subworkflows_filter
        snapshots = state.setdefault("component_snapshots", {})
        previous = snapshots.get(kind, {})
        if (
            not refresh
            and not names
            and previous.get("rows")
            and previous.get("version") == nf_version
            and previous.get("commit")
            and previous["commit"] == modules_head()
        ):
            return previous["rows"]

        commit = checkout_modules()
        rows = lint_components(kind, names, nextflow_version=nf_version)
        for row in rows:
            row["commit_sha"] = commit
        if not names and rows and not any(row["parse_error"] for row in rows):
            snapshots[kind] = {"commit": commit, "version": nf_version, "rows": rows}
        else:
            snapshots.pop(kind, None)
        return rows

    resources = []
    history_kinds = []
    for kind, resource, skip, names in (
        ("pipelines", strict_syntax_pipelines_resource, skip_pipelines, pipelines_filter),
        ("modules", strict_syntax_modules_resource, skip_modules, modules_filter),
        ("subworkflows", strict_syntax_subworkflows_resource, skip_subworkflows, subworkflows_filter),
    ):
        if not skip:
            detail = resource(partial(collect, kind), nextflow_version=nf_version, nextflow_sha=nf_sha)
            resources.append(_partial(detail, bool(names)))
            if not names:
                history_kinds.append(kind)

    def history_rows():
        for kind in history_kinds:
            yield _history_row(
                component_type=kind,
                date=date,
                nextflow_version=nf_version,
                nextflow_sha=nf_sha,
                entry=create_history_entry(collect(kind), include_prints_help=kind == "pipelines"),
            )

    if history_kinds:
        resources.append(strict_syntax_history_resource(history_rows()))
    return resources


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [part.strip() for part in value.split(",") if part.strip()]
    return items or None


def main(
    *,
    destination: str = "motherduck",
    pipelines: Annotated[str | None, "Comma-separated pipeline names to lint"] = None,
    modules: Annotated[str | None, "Comma-separated module names to lint"] = None,
    subworkflows: Annotated[str | None, "Comma-separated subworkflow names to lint"] = None,
    skip_pipelines: Annotated[bool, "Skip linting pipelines"] = False,
    skip_modules: Annotated[bool, "Skip linting modules"] = False,
    skip_subworkflows: Annotated[bool, "Skip linting subworkflows"] = False,
    no_cache: Annotated[bool, "Ignore commit cache and re-lint everything"] = False,
    backfill_history: Annotated[str | None, "Path to strict-syntax-health lint_results directory"] = None,
):
    """Run strict syntax linting and load results into MotherDuck."""
    logger.info("Starting strict-syntax linting pipeline...")

    if backfill_history:
        history_rows = load_history_backfill(backfill_history)
        pipeline = dlt.pipeline(
            pipeline_name="strict_syntax_pipeline",
            destination=destination,
            dataset_name="strict_syntax",
        )
        load_info = pipeline.run(strict_syntax_history_resource(history_rows))
        log_pipeline_stats(pipeline, load_info)
        logger.info("History backfill completed!")
        return

    pipeline = dlt.pipeline(
        pipeline_name="strict_syntax_pipeline",
        destination=destination,
        dataset_name="strict_syntax",
    )

    load_info = pipeline.run(
        strict_syntax_source(
            pipelines_filter=_split_csv(pipelines),
            modules_filter=_split_csv(modules),
            subworkflows_filter=_split_csv(subworkflows),
            skip_pipelines=skip_pipelines,
            skip_modules=skip_modules,
            skip_subworkflows=skip_subworkflows,
            no_cache=no_cache,
        )
    )

    log_pipeline_stats(pipeline, load_info)
    logger.info("Strict-syntax linting pipeline completed successfully!")
