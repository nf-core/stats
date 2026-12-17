import re
from pathlib import Path

import pytest

from nf_core_stats import strict_syntax_pipeline as ssp

SOURCES = Path(__file__).resolve().parents[2] / "sources" / "nfcore_db"


@pytest.mark.parametrize(
    ("resource", "table"),
    [
        (ssp.strict_syntax_pipelines_resource, "strict_syntax_pipelines"),
        (ssp.strict_syntax_modules_resource, "strict_syntax_modules"),
        (ssp.strict_syntax_subworkflows_resource, "strict_syntax_subworkflows"),
        (ssp.strict_syntax_history_resource, "strict_syntax_history"),
    ],
)
def test_resource_writes_the_table_the_dashboard_reads(resource, table):
    # dlt names a table after its resource, which defaults to the function name
    # (`..._resource`). The Evidence sources read `strict_syntax.<table>`, so the
    # names have to match or the page silently shows nothing.
    assert resource.name == table
    sql = (SOURCES / f"{table}.sql").read_text()
    assert re.search(rf"\bstrict_syntax\.{table}\b", sql)


def test_filtered_run_merges_instead_of_replacing():
    # `--pipelines rnaseq` from workflow_dispatch must not shrink the table to one row.
    full = ssp._partial(ssp.strict_syntax_pipelines_resource([], nextflow_version="x", nextflow_sha="y"), False)
    filtered = ssp._partial(ssp.strict_syntax_pipelines_resource([], nextflow_version="x", nextflow_sha="y"), True)
    assert full.write_disposition == "replace"
    assert filtered.write_disposition == "merge"


def test_modules_snapshot_is_not_reused_without_a_checkout(tmp_path, monkeypatch):
    # CI runners start empty: with no local nf-core/modules checkout, discovery finds nothing,
    # so an "unchanged" shortcut would write empty modules and subworkflows tables.
    from nf_core_stats.strict_syntax import modules

    cloned = []
    monkeypatch.setattr(modules, "get_remote_commit_hash", lambda *_: "abc123")
    monkeypatch.setattr(modules, "clone_modules_repo", lambda path: cloned.append(path))
    snapshot = {"_repo_commit": "abc123", "modules": {"fastqc": {"errors": 0}}}

    unchanged, commit = modules.prepare_modules_repo(
        snapshot=snapshot, no_cache=False, check_modules=True, check_subworkflows=True, modules_dir=tmp_path
    )
    assert (unchanged, commit, cloned) == (False, "abc123", [tmp_path])

    (tmp_path / ".git").mkdir()
    cloned.clear()
    unchanged, _ = modules.prepare_modules_repo(
        snapshot=snapshot, no_cache=False, check_modules=True, check_subworkflows=True, modules_dir=tmp_path
    )
    assert unchanged and not cloned
