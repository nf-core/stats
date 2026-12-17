"""Publications listed on https://nf-co.re/publications, with citation counts from OpenAlex.

The nf-core website keeps the list in one MDX file. Each entry is a `:::tip{title="..."}`
block with an `<Altmetric doi="..." />` tag and a `doi: [...]` line, under a `#` section
(`The nf-core project`, `Nextflow`, `Pipeline publications`, ...) and, for pipeline papers,
a `### [nf-core/<name>](...)` heading.

OpenAlex (https://openalex.org) works without an API key, but keyless use gets a small daily
budget shared by every caller, and runs then fail with 429. Set
`SOURCES__OPENALEX__API_KEY` (a free key) to get a budget of our own. A filter takes up to
100 DOIs, so a run costs one request per 50 DOIs.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

import dlt
from dlt.sources.helpers.requests import Client

from ._logging import logger

PUBLICATIONS_MDX_URL = (
    "https://raw.githubusercontent.com/nf-core/website/main/sites/main-site/src/content/about/publications.mdx"
)
OPENALEX_WORKS_URL = "https://api.openalex.org/works"
OPENALEX_BATCH_SIZE = 50

http_client = Client(request_timeout=60, request_max_attempts=5, request_backoff_factor=1, raise_for_status=False)

_SECTION = re.compile(r"^#\s+(.+?)\s*$")
_PIPELINE = re.compile(r"^###\s+\[?nf-core/([\w-]+)")
_TITLE = re.compile(r"^:::tip\{.*?title=\"([^\"]+)\"")
_DOI = re.compile(r"(?:<Altmetric doi=\"|^doi:\s*\[)(10\.\d{4,9}/[^\"\]\s]+)")


@dataclass
class ListedPublication:
    doi: str
    title: str | None
    section: str | None
    pipelines: list[str] = field(default_factory=list)


def parse_publications_mdx(text: str) -> list[ListedPublication]:
    """Return one entry per DOI, in page order, with every pipeline heading it appears under."""
    by_doi: dict[str, ListedPublication] = {}
    section = pipeline = title = None
    for line in text.splitlines():
        line = line.strip()
        if match := _SECTION.match(line):
            section, pipeline = match.group(1), None
            continue
        if match := _PIPELINE.match(line):
            pipeline = match.group(1)
            continue
        if match := _TITLE.match(line):
            title = match.group(1)
            continue
        if line == ":::":
            title = None
            continue
        for match in _DOI.finditer(line):
            doi = match.group(1).rstrip(".,;").lower()
            entry = by_doi.setdefault(doi, ListedPublication(doi=doi, title=title, section=section))
            if pipeline and pipeline not in entry.pipelines:
                entry.pipelines.append(pipeline)
    return list(by_doi.values())


def _openalex_doi(work: dict) -> str | None:
    doi = work.get("doi")
    return doi.removeprefix("https://doi.org/").lower() if doi else None


def _openalex_auth() -> dict[str, str]:
    """`api_key` query parameter when an OpenAlex key is configured, else nothing."""
    api_key = dlt.secrets.get("sources.openalex.api_key")
    return {"api_key": api_key} if api_key else {}


def fetch_openalex_works(dois: list[str]) -> dict[str, dict]:
    """Look DOIs up in OpenAlex in batches. Returns works keyed by lower-case DOI."""
    works: dict[str, dict] = {}
    select = "id,doi,title,publication_date,publication_year,type,cited_by_count,counts_by_year,primary_location"
    auth = _openalex_auth()
    for start in range(0, len(dois), OPENALEX_BATCH_SIZE):
        batch = dois[start : start + OPENALEX_BATCH_SIZE]
        response = http_client.get(
            OPENALEX_WORKS_URL,
            params={"filter": "doi:" + "|".join(batch), "per-page": OPENALEX_BATCH_SIZE, "select": select, **auth},
        )
        response.raise_for_status()
        for work in response.json()["results"]:
            if doi := _openalex_doi(work):
                works[doi] = work

    # OpenAlex merges a preprint into its published version, and the merged work carries the
    # journal DOI. A batch filter still matches the preprint DOI but returns the other DOI, so
    # look the unmatched ones up one by one. Callers dedupe on `openalex_id`.
    for doi in dois:
        if doi in works:
            continue
        response = http_client.get(f"{OPENALEX_WORKS_URL}/doi:{doi}", params={"select": select, **auth})
        if response.status_code == 404:
            continue
        response.raise_for_status()
        works[doi] = response.json()
    return works


def _journal(work: dict) -> str | None:
    source = (work.get("primary_location") or {}).get("source") or {}
    return source.get("display_name")


@dlt.source(name="publications")
def publications_source(mdx_text: str | None = None, works: dict[str, dict] | None = None):
    """nf-core publications and their citations. Pass `mdx_text` and `works` to skip the network."""
    if mdx_text is None:
        response = http_client.get(PUBLICATIONS_MDX_URL)
        response.raise_for_status()
        mdx_text = response.text
    listed = parse_publications_mdx(mdx_text)
    logger.info(f"Found {len(listed)} publications on nf-co.re/publications")
    if not listed:
        raise ValueError("No DOIs found in publications.mdx. Has the page format changed?")

    if works is None:
        works = fetch_openalex_works([p.doi for p in listed])
    missing = [p.doi for p in listed if p.doi not in works]
    if missing:
        logger.warning(f"{len(missing)} DOIs not found in OpenAlex: {', '.join(missing)}")

    snapshot_date = datetime.now(timezone.utc).date()

    @dlt.resource(name="publications", write_disposition="merge", primary_key="doi")
    def publications() -> Iterator[dict]:
        for pub in listed:
            work = works.get(pub.doi, {})
            yield {
                "doi": pub.doi,
                "title": work.get("title") or pub.title,
                "section": pub.section,
                "publication_date": work.get("publication_date"),
                "publication_year": work.get("publication_year"),
                "journal": _journal(work),
                "type": work.get("type"),
                "cited_by_count": work.get("cited_by_count"),
                "openalex_id": work.get("id"),
                "updated_at": snapshot_date,
            }

    @dlt.resource(name="publication_pipelines", write_disposition="merge", primary_key=["doi", "pipeline"])
    def publication_pipelines() -> Iterator[dict]:
        for pub in listed:
            for pipeline in pub.pipelines:
                yield {"doi": pub.doi, "pipeline": pipeline}

    @dlt.resource(name="publication_citations_by_year", write_disposition="merge", primary_key=["doi", "year"])
    def publication_citations_by_year() -> Iterator[dict]:
        for pub in listed:
            for row in works.get(pub.doi, {}).get("counts_by_year", []):
                yield {"doi": pub.doi, "year": row["year"], "cited_by_count": row["cited_by_count"]}

    @dlt.resource(name="publication_citation_snapshots", write_disposition="merge", primary_key=["doi", "date"])
    def publication_citation_snapshots() -> Iterator[dict]:
        for pub in listed:
            work = works.get(pub.doi)
            if work and work.get("cited_by_count") is not None:
                yield {"doi": pub.doi, "date": snapshot_date, "cited_by_count": work["cited_by_count"]}

    return [publications, publication_pipelines, publication_citations_by_year, publication_citation_snapshots]
