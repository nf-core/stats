import pytest
import requests

from nf_core_stats import github_pipeline
from nf_core_stats._github import RateLimitError


class _FakePipeline:
    """Stands in for a dlt pipeline: runs the resource generator, loads nothing."""

    last_trace = None

    def run(self, data):
        list(data)


def _stub(monkeypatch, *, rate_limited: str | None = None):
    ran = []

    def resource(name):
        def gen(*_args, **kwargs):
            ran.append(name)
            if name == rate_limited:
                error = RateLimitError("secondary rate limit", response=requests.Response())
                if name == "workflow_runs":
                    # workflow_runs ends early and reports the stop instead of raising.
                    kwargs["rate_limited"].append(error)
                    return
                raise error
            yield {"name": name}

        return gen

    monkeypatch.setattr(github_pipeline.dlt, "pipeline", lambda **_kwargs: _FakePipeline())
    monkeypatch.setattr(github_pipeline, "get_github_headers", lambda: {})
    monkeypatch.setattr(github_pipeline, "check_rate_limit", lambda _headers: None)
    monkeypatch.setattr(github_pipeline, "get_paginated_data", lambda _url, _headers: [])
    for name in [
        "org_members",
        "modules_container_conversion",
        "pr_reviews",
        "pipelines",
        "commit_stats",
        "traffic_stats",
        "issue_stats",
        "contributor_stats",
        "workflow_runs",
    ]:
        monkeypatch.setattr(github_pipeline, name, resource(name))
    return ran


def test_rate_limit_stops_run_and_exits_non_zero(monkeypatch):
    ran = _stub(monkeypatch, rate_limited="commit_stats")

    with pytest.raises(RuntimeError, match="rate limit during commit_stats") as excinfo:
        github_pipeline.main(destination="duckdb")

    # The run stops at the rate limit instead of firing doomed requests at later resources.
    assert ran == ["org_members", "modules_container_conversion", "pr_reviews", "pipelines", "commit_stats"]
    assert isinstance(excinfo.value.__cause__, RateLimitError)


def test_complete_run_succeeds(monkeypatch):
    ran = _stub(monkeypatch)

    github_pipeline.main(destination="duckdb")

    assert len(ran) == 9


def test_workflow_runs_early_stop_exits_non_zero(monkeypatch):
    ran = _stub(monkeypatch, rate_limited="workflow_runs")

    with pytest.raises(RuntimeError, match="rate limit during workflow_runs"):
        github_pipeline.main(destination="duckdb")

    assert len(ran) == 9
