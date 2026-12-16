from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from nf_core_stats import github_pipeline


def test_smoke_reads_one_small_issue_page_per_repository(monkeypatch):
    calls = []

    def request(url, headers):
        calls.append(urlsplit(url))
        response = requests.Response()
        response.status_code = 200
        response._content = b"[]"
        response.headers["Link"] = '<https://api.github.com/next>; rel="next"'
        return response

    monkeypatch.setattr(github_pipeline, "check_rate_limit", lambda *a, **kw: {"remaining": 900})
    monkeypatch.setattr(github_pipeline, "github_request", request)
    monkeypatch.setattr(github_pipeline, "get_paginated_data", lambda *_: pytest.fail("unexpected pagination"))
    repos = [{"name": "tools"}, {"name": "rna"}]
    assert list(github_pipeline.issue_stats("org", {}, repos, sample_issues=True)) == []
    assert [call.path for call in calls] == ["/repos/org/tools/issues", "/repos/org/rna/issues"]
    assert all(parse_qs(call.query)["per_page"] == ["5"] for call in calls)


def test_sample_cannot_advance_production_cursor():
    with pytest.raises(ValueError, match="duckdb"):
        github_pipeline.main(destination="motherduck", sample_issues=True)
