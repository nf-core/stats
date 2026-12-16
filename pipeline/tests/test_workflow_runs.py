from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from nf_core_stats import workflow_runs as wr
from nf_core_stats._github import RateLimitError


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _run(run_id, created="2026-12-01T10:00:00Z"):
    return {
        "id": run_id,
        "name": "CI",
        "workflow_id": 7,
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_branch": "dev",
        "conclusion": "success",
        "run_number": run_id,
        "run_attempt": 1,
        "created_at": created,
        "run_started_at": "2026-12-01T10:00:05Z",
        "updated_at": "2026-12-01T10:10:05Z",
    }


def test_run_row_duration():
    row = wr.run_row("rnaseq", _run(1))
    assert row["duration_seconds"] == 600
    assert row["repo"] == "rnaseq"
    assert row["workflow_name"] == "CI"


def test_run_row_drops_negative_duration():
    run = _run(1) | {"updated_at": "2026-12-01T09:00:00Z"}
    assert wr.run_row("rnaseq", run)["duration_seconds"] is None


def test_large_window_is_split_into_days(monkeypatch):
    calls = []

    def fake_request(url, headers):
        query = parse_qs(urlparse(url).query)
        created, page = query["created"][0], int(query["page"][0])
        calls.append((created, page))
        if ".." in created:
            return FakeResponse({"total_count": 1500, "workflow_runs": [_run(i) for i in range(100)]})
        # 150 runs per day: two pages.
        day = int(created[-2:])
        runs = [_run(day * 1000 + (page - 1) * 100 + i) for i in range(100 if page == 1 else 50)]
        return FakeResponse({"total_count": 150, "workflow_runs": runs})

    monkeypatch.setattr(wr, "github_request", fake_request)
    runs = list(wr.repo_runs("nf-core", "modules", date(2026, 12, 1), date(2026, 12, 3), {}))

    assert len(runs) == 450
    assert len({r["id"] for r in runs}) == 450
    # The range query is only probed, then every day is read in full.
    assert calls[0] == ("2026-12-01..2026-12-03", 1)
    assert ("2026-12-02", 2) in calls
    assert not any(".." in created and page > 1 for created, page in calls)


def test_resource_uses_cursor_and_skips_archived(monkeypatch):
    seen = []

    def fake_repo_runs(organization, repo, since, until, headers):
        seen.append((repo, since))
        if repo == "broken":
            raise requests.HTTPError("500")
        return iter([_run(len(seen))])

    monkeypatch.setattr(wr, "repo_runs", fake_repo_runs)
    state: dict = {"workflow_runs_covered_until": {"rnaseq": "2026-12-10"}}
    monkeypatch.setattr(wr.dlt.current, "source_state", lambda: state)

    repos = [{"name": "rnaseq"}, {"name": "old", "archived": True}, {"name": "broken"}, {"name": "sarek"}]
    rows = list(wr.workflow_runs.__wrapped__("nf-core", {}, repos, backfill_days=30))

    assert [r["repo"] for r in rows] == ["rnaseq", "sarek"]
    assert seen[0] == ("rnaseq", date(2026, 12, 8))
    assert [repo for repo, _ in seen] == ["rnaseq", "broken", "sarek"]
    covered = state["workflow_runs_covered_until"]
    assert "broken" not in covered and "sarek" in covered


def test_rate_limit_stops_the_resource(monkeypatch):
    def limited(*args):
        raise RateLimitError("secondary rate limit")

    monkeypatch.setattr(wr, "repo_runs", limited)
    monkeypatch.setattr(wr.dlt.current, "source_state", lambda: {})
    with pytest.raises(RateLimitError):
        list(wr.workflow_runs.__wrapped__("nf-core", {}, [{"name": "rnaseq"}]))
