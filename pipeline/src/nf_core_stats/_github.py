import time
from datetime import datetime, timezone

import dlt
import requests
from dlt.sources.helpers.requests import Client
from dlt.sources.helpers.rest_client import RESTClient
from dlt.sources.helpers.rest_client.paginators import HeaderLinkPaginator

from ._logging import logger

# Configure DLT requests client with retry settings
# This client automatically retries 429 errors and respects Retry-After headers
http_client = Client(
    request_timeout=60,
    request_max_attempts=5,
    request_backoff_factor=1,
    request_max_retry_delay=300,
    raise_for_status=False,  # We'll handle status codes manually for better error messages
)

rest_client = RESTClient(
    base_url="https://api.github.com",
    paginator=HeaderLinkPaginator(),
    session=http_client.session,
)


class RateLimitError(requests.HTTPError):
    """GitHub primary or secondary rate limit hit. Abort the run; dlt resumes next schedule."""


def find_rate_limit_error(exc: BaseException) -> RateLimitError | None:
    """Find a RateLimitError in an exception's cause chain.

    dlt wraps exceptions raised inside a resource generator as
    PipelineStepFailed -> ResourceExtractionError -> RateLimitError, so callers of
    `pipeline.run()` cannot catch RateLimitError directly.
    """
    seen = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, RateLimitError):
            return current
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return None


def get_github_headers(api_token: str | None = None) -> dict:
    """Get GitHub API headers with authentication.

    The token is resolved here, at call time, not as a default argument: a default would
    read dlt secrets at import and break `nf_core_stats --help` when no token is set.
    """
    if api_token is None:
        api_token = dlt.secrets.get("sources.github_pipeline.github.api_token")
    if not api_token:
        raise ValueError(
            "GitHub API token is not configured. Please set SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN in your secrets."
        )
    return {"Authorization": f"token {api_token}", "Accept": "application/vnd.github.v3+json"}


def check_rate_limit(headers: dict, min_remaining: int = 100) -> dict:
    """Check GitHub API rate limit status

    Args:
        headers: GitHub API headers
        min_remaining: Minimum requests that should remain

    Returns:
        dict with 'remaining', 'limit', 'reset' keys
    """
    response = github_request("https://api.github.com/rate_limit", headers)
    rate_limit = response.json()["resources"]["core"]

    remaining = rate_limit["remaining"]
    limit = rate_limit["limit"]
    reset_time = rate_limit["reset"]
    reset_datetime = datetime.fromtimestamp(reset_time, tz=timezone.utc)

    logger.info(f"Rate limit: {remaining}/{limit} remaining (resets at {reset_datetime})")

    if remaining < min_remaining:
        logger.warning(f"Low rate limit: only {remaining} requests remaining (minimum: {min_remaining})")

    return {"remaining": remaining, "limit": limit, "reset": reset_time}


def raise_for_github_errors(response: requests.Response) -> None:
    """Raise a diagnosable error for GitHub auth failures and rate limits.

    Rate-limit-shaped 403s and 429s raise `RateLimitError` so callers can abort the run
    instead of firing thousands of doomed requests. Other statuses are left alone for
    `raise_for_status()`.
    """
    if response.status_code == 401:
        logger.error(
            "GitHub API returned 401 Unauthorized - the API token is invalid, revoked, or expired. "
            "Rotate the GH_TOKEN_STATS_PAGE repository secret."
        )
        raise requests.HTTPError(
            "GitHub API authentication failed (401 Unauthorized). "
            "The token is invalid or expired - rotate the GH_TOKEN_STATS_PAGE repository secret.",
            response=response,
        )

    # 403 covers both primary quota exhaustion (X-RateLimit-Remaining: 0) and secondary
    # rate limits (bursty traffic), which carry Retry-After and/or a body marker and have
    # their own reset independent of the core bucket.
    if response.status_code == 403:
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset_time = response.headers.get("X-RateLimit-Reset")
        resource = response.headers.get("X-RateLimit-Resource")
        retry_after = response.headers.get("Retry-After")

        is_rate_limited = remaining == "0" or retry_after is not None or "secondary rate limit" in response.text.lower()
        if is_rate_limited:
            reset_datetime = (
                datetime.fromtimestamp(int(reset_time), tz=timezone.utc)
                if reset_time and reset_time.isdigit()
                else "unknown"
            )
            message = (
                f"Rate limited (403). resource={resource} remaining={remaining} "
                f"reset={reset_datetime} retry_after={retry_after}. Aborting run; resumes next schedule."
            )
            logger.error(message)
            raise RateLimitError(message, response=response)

    # DLT client handles 429 automatically with retries, but if it still fails after retries, we should fail fast
    if response.status_code == 429:
        # Retry-After is a delay or HTTP date, not a Unix timestamp.
        raise RateLimitError(
            f"GitHub API rate limit hit after retries (429). reset={response.headers.get('X-RateLimit-Reset')} "
            f"retry_after={response.headers.get('Retry-After')}",
            response=response,
        )


def github_request(url: str, headers: dict, *, params: dict | None = None) -> requests.Response:
    """Make GitHub API request with rate limit handling using DLT's retry-enabled client

    The http_client automatically:
    - Retries 429 (rate limit) errors with exponential backoff
    - Respects Retry-After headers from GitHub
    - Retries transient network errors and 5xx server errors
    - Uses configurable backoff (1s, 2s, 4s, 8s, 16s)

    Note: For rate limit hits (403/429 with rate-limit markers), we fail fast with
    `RateLimitError` to let DLT's incremental loading resume on the next run.
    """
    response = http_client.get(url, headers=headers, params=params)
    raise_for_github_errors(response)
    response.raise_for_status()
    return response


# A secondary limit on GraphQL (GitHub caps server CPU time per minute, and nested search
# queries are expensive) answers 403 with a short Retry-After while the hourly quota is untouched.
# Waiting it out is what GitHub asks for; aborting would lose the whole nightly run.
GRAPHQL_SECONDARY_LIMIT_RETRIES = 3
GRAPHQL_MAX_RETRY_AFTER = 300


def _secondary_retry_after(response: requests.Response) -> int | None:
    """Seconds to wait for a secondary rate limit, or None if this is not one worth waiting for."""
    if response.status_code not in (403, 429) or response.headers.get("X-RateLimit-Remaining") == "0":
        return None
    retry_after = response.headers.get("Retry-After")
    if retry_after is None or not retry_after.isdigit():
        return None
    seconds = int(retry_after)
    return seconds if seconds <= GRAPHQL_MAX_RETRY_AFTER else None


def github_graphql(query: str, variables: dict, headers: dict) -> dict:
    """Run a GitHub GraphQL query and return its `data`.

    A secondary rate limit with a short Retry-After is waited out and retried a few times.
    A GraphQL rate limit arrives as HTTP 200 with an error of type `RATE_LIMITED`,
    which still raises `RateLimitError` so the run stops instead of retrying blindly.
    """
    for attempt in range(GRAPHQL_SECONDARY_LIMIT_RETRIES + 1):
        response = http_client.post(
            "https://api.github.com/graphql",
            json={"query": query, "variables": variables},
            headers=headers,
        )
        wait = _secondary_retry_after(response)
        if wait is None or attempt == GRAPHQL_SECONDARY_LIMIT_RETRIES:
            break
        logger.warning(
            f"GraphQL secondary rate limit ({response.status_code}); waiting {wait}s "
            f"(retry {attempt + 1}/{GRAPHQL_SECONDARY_LIMIT_RETRIES})"
        )
        time.sleep(wait)
    raise_for_github_errors(response)
    response.raise_for_status()
    body = response.json()
    if errors := body.get("errors"):
        if any(error.get("type") == "RATE_LIMITED" for error in errors):
            raise RateLimitError(f"GraphQL rate limit hit: {errors}", response=response)
        raise requests.HTTPError(f"GraphQL query failed: {errors}", response=response)
    return body["data"]


def get_paginated_data(url: str, headers: dict):
    """Get all paginated results from GitHub API"""
    all_results = []

    try:
        for page in rest_client.paginate(url, headers=headers):
            if isinstance(page, list):
                all_results.extend(page)
            else:
                return page  # Non-paginated response
    except requests.HTTPError as e:
        if e.response is not None:
            raise_for_github_errors(e.response)
        raise

    return all_results


def get_file_contents(owner: str, repo: str, path: str, headers: dict, ref: str | None = None) -> str:
    """Get the contents of a file from a GitHub repository

    Args:
        owner: Repository owner (e.g., 'nf-core')
        repo: Repository name (e.g., 'rnaseq')
        path: Path to the file in the repository (e.g., 'nextflow.config')
        headers: GitHub API headers
        ref: Git reference (branch, tag, or commit SHA). If None, uses the repository's default branch

    Returns:
        The decoded file contents as a string

    Raises:
        requests.HTTPError: If the file is not found or other API errors
    """
    import base64

    # The Contents API defaults to the repo's default branch when ref is omitted.
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path.lstrip('/')}"
    response = github_request(url, headers, params={"ref": ref} if ref else None)
    data = response.json()

    # GitHub returns base64-encoded content
    if "content" in data:
        content = base64.b64decode(data["content"]).decode("utf-8")
        return content
    else:
        raise ValueError(f"No content found in response for {owner}/{repo}/{path}")
