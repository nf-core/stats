from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from dlt.extract.exceptions import ResourceExtractionError

from nf_core_stats import _github, github_pipeline


def test_issue_cursor_does_not_skip_older_updates_in_later_repos(monkeypatch):
    def issues(url, headers):
        repo = urlsplit(url).path.split("/")[3]
        updated = "2025-02-01T00:00:00Z" if repo == "newer" else "2024-12-01T00:00:00Z"
        if updated <= parse_qs(urlsplit(url).query)["since"][0]:
            return []
        return [
            {
                "number": 1,
                "user": {"login": "author"},
                "comments": 0,
                "state": "open",
                "created_at": updated,
                "updated_at": updated,
                "closed_at": None,
                "html_url": url,
            }
        ]

    monkeypatch.setattr(github_pipeline, "check_rate_limit", lambda *a, **kw: {"remaining": 900})
    monkeypatch.setattr(github_pipeline, "get_paginated_data", issues)
    repos = [{"name": "newer"}, {"name": "older"}]
    rows = list(github_pipeline.issue_stats("org", {}, repos))
    assert {row["pipeline_name"] for row in rows} == {"newer", "older"}


def test_issue_failure_cannot_advance_shared_cursor(monkeypatch):
    def unavailable(url, headers):
        raise requests.Timeout("listing issues")

    monkeypatch.setattr(github_pipeline, "check_rate_limit", lambda *a, **kw: {"remaining": 900})
    monkeypatch.setattr(github_pipeline, "get_paginated_data", unavailable)
    with pytest.raises(ResourceExtractionError) as error:
        list(github_pipeline.issue_stats("org", {}, [{"name": "unavailable"}]))
    assert isinstance(error.value.__cause__, requests.Timeout)


def test_citation_config_rate_limit_stops_collection(monkeypatch):
    response = requests.Response()
    response.status_code = 403
    response.headers["Retry-After"] = "120"
    monkeypatch.setattr(_github.http_client, "get", lambda *a, **kw: response)
    with pytest.raises(_github.RateLimitError):
        _github.get_file_contents("org", "repo", "nextflow.config", {})


def test_wrapped_rate_limit_stops_run_and_reports_failure(monkeypatch):
    class Pipeline:
        def run(self, resource):
            raise RuntimeError("extraction failed") from _github.RateLimitError("secondary rate limit")

    monkeypatch.setattr(github_pipeline.dlt, "pipeline", lambda **kw: Pipeline())
    monkeypatch.setattr(github_pipeline, "get_github_headers", lambda: {})
    monkeypatch.setattr(github_pipeline, "check_rate_limit", lambda headers: {})
    monkeypatch.setattr(github_pipeline, "get_paginated_data", lambda url, headers: [])
    with pytest.raises(RuntimeError, match="rate limit during org_members") as error:
        github_pipeline.main(destination="duckdb", resources=["org_members"])
    assert isinstance(error.value.__cause__, _github.RateLimitError)
