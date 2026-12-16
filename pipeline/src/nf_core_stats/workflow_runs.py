"""GitHub Actions workflow runs across the nf-core organisation (issue #98).

GitHub has no API for the organisation's Actions usage metrics page, so this lists completed
workflow runs per repository and stores one row per run. Run time is wall-clock
(`run_started_at` to `updated_at`), not the billed minutes summed over a run's jobs: those need
one extra request per run.

The runs list returns at most 1,000 results for a filtered query. A window that holds more is
split into single days.
"""

from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

import dlt
import requests

from ._github import RateLimitError, github_request
from ._logging import logger

BACKFILL_DAYS = 30
# Runs created before the cursor can still be in progress at the last run. Look back this far.
LOOKBACK_DAYS = 2
PER_PAGE = 100
MAX_RESULTS = 1000


def _parse_time(value: str | None) -> datetime | None:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if value else None


def run_row(repo: str, run: dict) -> dict:
    started = _parse_time(run.get("run_started_at"))
    updated = _parse_time(run.get("updated_at"))
    duration = (updated - started).total_seconds() if started and updated else None
    return {
        "id": run["id"],
        "repo": repo,
        "workflow_id": run.get("workflow_id"),
        "workflow_name": run.get("name"),
        "workflow_path": run.get("path"),
        "event": run.get("event"),
        "head_branch": run.get("head_branch"),
        "conclusion": run.get("conclusion"),
        "run_number": run.get("run_number"),
        "run_attempt": run.get("run_attempt"),
        "created_at": run.get("created_at"),
        "run_started_at": run.get("run_started_at"),
        "updated_at": run.get("updated_at"),
        # Negative when a re-run's started time moved past a stale updated time.
        "duration_seconds": duration if duration is None or duration >= 0 else None,
    }


def _list_runs(organization: str, repo: str, created: str, headers: dict) -> tuple[int, Iterator[dict]]:
    """Return the total count for a `created` filter and an iterator over its runs (max 1,000)."""

    def page_url(page: int) -> str:
        query = urlencode({"created": created, "status": "completed", "per_page": PER_PAGE, "page": page})
        return f"https://api.github.com/repos/{organization}/{repo}/actions/runs?{query}"

    first = github_request(page_url(1), headers).json()
    total = first.get("total_count", 0)

    def runs() -> Iterator[dict]:
        yield from first.get("workflow_runs", [])
        pages = (min(total, MAX_RESULTS) + PER_PAGE - 1) // PER_PAGE
        for page in range(2, pages + 1):
            yield from github_request(page_url(page), headers).json().get("workflow_runs", [])

    return total, runs()


def repo_runs(organization: str, repo: str, since: date, until: date, headers: dict) -> Iterator[dict]:
    """Completed runs created from `since` to `until`, both inclusive."""
    total, runs = _list_runs(organization, repo, f"{since.isoformat()}..{until.isoformat()}", headers)
    if total <= MAX_RESULTS:
        yield from runs
        return
    logger.info(f"{repo}: {total} runs from {since} to {until}, splitting into days")
    day = since
    while day <= until:
        total, runs = _list_runs(organization, repo, day.isoformat(), headers)
        if total > MAX_RESULTS:
            logger.warning(f"{repo}: {total} runs on {day}; GitHub returns only {MAX_RESULTS}")
        yield from runs
        day += timedelta(days=1)


@dlt.resource(name="workflow_runs", write_disposition="merge", primary_key="id")
def workflow_runs(
    organization: str,
    headers: dict,
    repos: list[dict],
    backfill_days: int = BACKFILL_DAYS,
    rate_limited: list[RateLimitError] | None = None,
) -> Iterator[dict]:
    """One row per completed Actions workflow run, incremental per repository.

    The cursor for each repository is the last day fully covered. A run re-reads the
    `LOOKBACK_DAYS` before it, to catch runs that were still going last time; the merge on
    `id` keeps one row per run, with its latest attempt.

    On a rate limit it stops sending requests and ends early instead of raising. dlt drops
    everything a resource extracted when it raises, cursors included, so raising would throw
    away the repositories already read and the 30-day backfill would restart from zero every
    day. Ending early loads them, and the next run starts with the least recently covered
    repositories. Pass a `rate_limited` list to learn about the stop: the error is appended
    to it, so the caller can fail the run after the load.
    """
    state = dlt.current.source_state().setdefault("workflow_runs_covered_until", {})
    today = datetime.now(timezone.utc).date()
    # Never-covered repositories first, then the stalest, so a cut-short run still progresses.
    active = sorted((repo for repo in repos if not repo.get("archived")), key=lambda r: state.get(r["name"], ""))
    logger.info(f"Collecting workflow runs for {len(active)} repositories")

    for done, repo in enumerate(active):
        name = repo["name"]
        covered = state.get(name)
        since = (
            date.fromisoformat(covered) - timedelta(days=LOOKBACK_DAYS)
            if covered
            else today - timedelta(days=backfill_days)
        )
        try:
            # Collect before yielding, so a failed repo leaves no partial rows and keeps its cursor.
            rows = [run_row(name, run) for run in repo_runs(organization, name, since, today, headers)]
        except RateLimitError as e:
            logger.error(
                f"Rate limited after {done} of {len(active)} repositories: {e}. "
                "Loading what was read; the rest resume next run."
            )
            if rate_limited is not None:
                rate_limited.append(e)
            return
        except requests.RequestException as e:
            logger.warning(f"Failed to list workflow runs for {name}: {e}")
            continue
        logger.debug(f"{name}: {len(rows)} runs since {since}")
        yield from rows
        # Today is not over: only yesterday is fully covered.
        state[name] = (today - timedelta(days=1)).isoformat()
