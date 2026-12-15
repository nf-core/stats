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
