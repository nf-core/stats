import pytest

from nf_core_stats.citations_pipeline import _normalize_doi, _parse_doi_from_nextflow_config


def test_parse_doi_strips_url_prefix():
    config = "manifest {\n    name = 'nf-core/x'\n    doi = 'https://doi.org/10.1371/journal.pcbi.1012265'\n}\n"
    assert _parse_doi_from_nextflow_config(config) == "10.1371/journal.pcbi.1012265"


def test_parse_doi_without_manifest_is_none():
    assert _parse_doi_from_nextflow_config("params { foo = 1 }") is None


def test_normalize_keeps_valid_doi():
    assert _normalize_doi(" 10.5281/zenodo.14916661 ") == "10.5281/zenodo.14916661"


def test_normalize_repairs_leading_typo():
    # Real typo in nf-core/variantbenchmarking's nextflow.config.
    assert _normalize_doi("110.5281/zenodo.14916661") == "10.5281/zenodo.14916661"


def test_normalize_rejects_non_doi():
    assert _normalize_doi("not-a-doi") is None


def test_publications_failure_does_not_block_pipeline_citations(monkeypatch):
    from nf_core_stats import citations_pipeline

    ran = []

    class FakePipeline:
        def run(self, data):
            return data

    def failing_publications():
        ran.append("publications")
        raise RuntimeError("OpenAlex 429")

    def semanticscholar():
        ran.append("pipeline_citations")
        return "loaded"

    monkeypatch.setattr(citations_pipeline.dlt, "pipeline", lambda **_kwargs: FakePipeline())
    monkeypatch.setattr(citations_pipeline, "publications_source", failing_publications)
    monkeypatch.setattr(citations_pipeline, "semanticscholar_source", semanticscholar)
    monkeypatch.setattr(citations_pipeline, "log_pipeline_stats", lambda *_args: None)

    with pytest.raises(RuntimeError, match="failed for: publications") as excinfo:
        citations_pipeline.main(destination="duckdb")

    assert ran == ["publications", "pipeline_citations"]
    assert str(excinfo.value.__cause__) == "OpenAlex 429"


def test_openalex_key_is_sent_only_when_configured(monkeypatch):
    from nf_core_stats import publications

    monkeypatch.delenv("SOURCES__OPENALEX__API_KEY", raising=False)
    assert publications._openalex_auth() == {}

    monkeypatch.setenv("SOURCES__OPENALEX__API_KEY", "fixture-key")
    assert publications._openalex_auth() == {"api_key": "fixture-key"}
