import itertools
import re
from datetime import datetime, timezone
from typing import Literal

import dlt
import requests
from semanticscholar import SemanticScholar, SemanticScholarException

from ._github import RateLimitError, get_file_contents, get_github_headers, github_request
from ._logging import log_pipeline_stats, logger
from .publications import publications_source


def _get_pipeline_names(headers) -> list[str]:
    pipeline_names_url = "https://raw.githubusercontent.com/nf-core/website/main/public/pipeline_names.json"
    try:
        return github_request(pipeline_names_url, headers).json()["pipeline"]
    except (requests.RequestException, KeyError) as e:
        logger.warning(f"Failed to get pipeline names from nf-core website: {e}")
        raise


def _parse_doi_from_nextflow_config(file_contents) -> str | None:
    """Parse DOI from nextflow.config manifest section

    Extracts the DOI value from the manifest.doi field, removing any URL prefix.
    The DOI pattern typically looks like: 10.XXXX/...

    Args:
        file_contents: The contents of the nextflow.config file as a string

    Returns:
        The DOI string (e.g., '10.1371/journal.pcbi.1012265') or None if not found
    """
    # First, extract the manifest section
    # Match from 'manifest {' to the closing '}'
    manifest_pattern = r"manifest\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}"
    manifest_match = re.search(manifest_pattern, file_contents, re.DOTALL)

    if not manifest_match:
        return None

    manifest_content = manifest_match.group(1)

    # Now look for the doi field within the manifest section
    # Match: doi = 'https://doi.org/10.1371/journal.pcbi.1012265'
    # or:    doi = '10.1371/journal.pcbi.1012265'
    doi_pattern = r"doi\s*=\s*['\"](?:https?://doi\.org/)?([0-9]+\.[0-9]+/[^'\"]+)['\"]"

    doi_match = re.search(doi_pattern, manifest_content)
    if doi_match:
        return doi_match.group(1)

    return None


_DOI_PREFIX = re.compile(r"10\.\d{4,9}/")


def _normalize_doi(doi: str) -> str | None:
    """Return a DOI that starts with the `10.` directory indicator, or None if there is none.

    Upstream configs carry typos such as `110.5281/zenodo.14916661`
    (nf-core/variantbenchmarking). Semantic Scholar rejects those, so trim anything
    before the first `10.NNNN/` prefix and warn, so the typo stays visible in the logs.
    """
    doi = doi.strip()
    if doi.startswith("10.") and _DOI_PREFIX.match(doi):
        return doi
    match = _DOI_PREFIX.search(doi)
    if match is None:
        logger.warning(f"Skipping malformed DOI: {doi!r}")
        return None
    fixed = doi[match.start() :]
    logger.warning(f"Malformed DOI {doi!r}; using {fixed!r}. Fix it in the pipeline's nextflow.config.")
    return fixed


def _get_citations_for_pipeline(pipeline_name: str, github_headers: dict):
    try:
        nextflow_config = get_file_contents("nf-core", pipeline_name, "nextflow.config", github_headers)
    except RateLimitError:
        raise
    except (requests.HTTPError, ValueError) as e:
        logger.error(f"Failed to get nextflow.config for {pipeline_name}: {e}")
        return

    # multiple dois might be separated by commata
    doi_str = _parse_doi_from_nextflow_config(nextflow_config)
    if doi_str is None:
        logger.info(f"No doi found in `nextflow.config` for {pipeline_name}")
        return

    dois = [doi for x in doi_str.split(",") if (doi := _normalize_doi(x))]

    sch = SemanticScholar()
    for doi in dois:
        try:
            # TODO consider using a semantischolar API key for more reliable queries
            # > Most Semantic Scholar endpoints are available to the public without authentication,
            # > but they are rate-limited to 1000 requests per second shared among all unauthenticated users.
            # > Requests may also be further throttled during periods of heavy use.
            #
            # When using an API key we get an guaranteed rate limit of one request per second
            # (https://www.semanticscholar.org/product/api)
            paper = sch.get_paper(doi)
            yield {
                "pipeline_name": pipeline_name,
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "doi": doi,
                "paper_title": paper.title,
                "citation_count": paper.citationCount,
                "influencial_paper_citation_count": paper.influentialCitationCount,
            }
        except SemanticScholarException.ObjectNotFoundException:
            logger.warning(f"DOI not found: {doi}")


@dlt.source(name="semanticscholar")
def semanticscholar_source():
    github_headers = get_github_headers()
    pipelines = _get_pipeline_names(github_headers)

    return [dlt.resource(pipeline_citations(pipelines, github_headers), name="pipeline_citations")]


@dlt.resource(write_disposition="merge", primary_key=["pipeline_name", "doi", "timestamp"])
def pipeline_citations(pipelines: list[str], github_headers: dict):
    yield from itertools.chain.from_iterable(
        _get_citations_for_pipeline(pipeline, github_headers) for pipeline in pipelines
    )


def main(
    *,
    destination="motherduck",
    resources: list[Literal["pipeline_citations", "publications"]] | None = None,
):
    """
    Run the citations data ingestion pipeline

    Args:
        destination: dlt backend. Use 'motherduck' for production. Can use 'duckdb' for local testing
        resources: Sources to run. If None, run all. `pipeline_citations` reads each pipeline's
            manifest DOI (needs a GitHub token) and asks Semantic Scholar. `publications` reads
            nf-co.re/publications and asks OpenAlex (no token needed).
    """
    logger.info("Starting citation stats data pipeline...")

    pipeline = dlt.pipeline(
        pipeline_name="citation_stats",
        destination=destination,
        dataset_name="citations",
    )

    # The two sources call different APIs, so one failing (an OpenAlex 429, say) must not
    # stop the other from loading. Run both, then fail the run if either failed.
    sources = []
    if resources is None or "publications" in resources:
        sources.append(("publications", publications_source))
    if resources is None or "pipeline_citations" in resources:
        sources.append(("pipeline_citations", semanticscholar_source))

    failed: list[tuple[str, Exception]] = []
    for name, source in sources:
        try:
            load_info = pipeline.run(source())
            log_pipeline_stats(pipeline, load_info)
        except Exception as e:
            logger.error(f"❌ {name} failed: {e}")
            failed.append((name, e))

    if failed:
        names = ", ".join(name for name, _ in failed)
        raise RuntimeError(f"Citation stats data pipeline failed for: {names}") from failed[0][1]

    logger.info("Citation stats data pipeline completed successfully!")
