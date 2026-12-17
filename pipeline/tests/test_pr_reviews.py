from datetime import datetime, timedelta, timezone

from nf_core_stats import github_pipeline as gh


def test_review_collection_paginates_excludes_pending_and_recovers_after_a_gap(monkeypatch):
    today = datetime.now(timezone.utc).date()
    last_run = today - timedelta(days=5)
    state = {"last_review_scan": last_run.isoformat(), "history_before": "2018-01-01"}
    monkeypatch.setattr(gh.dlt.current, "resource_state", lambda: state)
    calls = []

    def graphql(query, variables, headers):
        calls.append(variables)
        review = {
            "id": "submitted",
            "author": {"login": "alice"},
            "submittedAt": "2026-11-15T00:00:00Z",
            "state": "APPROVED",
        }
        if "q" in variables:
            pr = {
                "id": "PR",
                "number": 42,
                "repository": {"name": "tools"},
                "author": {"login": "bob"},
                "reviews": {
                    "nodes": [review | {"id": "pending", "state": "PENDING"}],
                    "pageInfo": {"hasNextPage": True, "endCursor": "more"},
                },
            }
            return {"search": {"issueCount": 1, "nodes": [pr], "pageInfo": {"hasNextPage": False}}}
        return {"node": {"reviews": {"nodes": [review], "pageInfo": {"hasNextPage": False}}}}

    monkeypatch.setattr(gh, "github_graphql", graphql)
    rows = list(gh.pr_reviews.__wrapped__("nf-core", {}))
    assert f"updated:{last_run}..{today}" in calls[0]["q"]
    assert calls[1] == {"id": "PR", "cursor": "more"}
    assert [(r["review_id"], r["pr_author"], r["reviewer"], r["pr_number"]) for r in rows] == [
        ("submitted", "bob", "alice", 42)
    ]
    assert state["last_review_scan"] == today.isoformat()
