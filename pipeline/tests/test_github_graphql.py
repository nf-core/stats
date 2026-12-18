import pytest
import requests

from nf_core_stats import _github
from nf_core_stats._github import RateLimitError, github_graphql


def _response(status: int, headers: dict | None = None, body: bytes = b'{"data": {"ok": true}}') -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    response._content = body
    return response


SECONDARY = _response(403, {"Retry-After": "60"}, b'{"message": "You have exceeded a secondary rate limit."}')


def _serve(monkeypatch, responses: list[requests.Response]) -> list[float]:
    calls = iter(responses)
    sleeps: list[float] = []
    monkeypatch.setattr(_github.http_client, "post", lambda *args, **kwargs: next(calls))
    monkeypatch.setattr(_github.time, "sleep", sleeps.append)
    return sleeps


def test_secondary_limit_is_waited_out_and_retried(monkeypatch):
    sleeps = _serve(monkeypatch, [SECONDARY, SECONDARY, _response(200)])

    assert github_graphql("query", {}, {}) == {"ok": True}
    assert sleeps == [60, 60]


def test_secondary_limit_still_stops_the_run_after_the_retries(monkeypatch):
    sleeps = _serve(monkeypatch, [SECONDARY] * 4)

    with pytest.raises(RateLimitError):
        github_graphql("query", {}, {})
    assert sleeps == [60, 60, 60]


def test_exhausted_hourly_quota_is_not_retried(monkeypatch):
    quota = _response(403, {"Retry-After": "60", "X-RateLimit-Remaining": "0"}, b"{}")
    sleeps = _serve(monkeypatch, [quota])

    with pytest.raises(RateLimitError):
        github_graphql("query", {}, {})
    assert sleeps == []
