import os

from nf_core_stats import _drop_unresolved_op_refs


def test_unresolved_op_refs_are_dropped(monkeypatch):
    monkeypatch.setenv("SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN", "op://Dev/GitHub PAT stats page/credential")
    monkeypatch.setenv("DESTINATION__MOTHERDUCK__CREDENTIALS__DATABASE", "nf_core_stats_bot")
    dropped = _drop_unresolved_op_refs()
    assert dropped == ["SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN"]

    assert "SOURCES__GITHUB_PIPELINE__GITHUB__API_TOKEN" not in os.environ
    assert os.environ["DESTINATION__MOTHERDUCK__CREDENTIALS__DATABASE"] == "nf_core_stats_bot"
