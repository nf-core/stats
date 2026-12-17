import re
from pathlib import Path

import dlt
import duckdb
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
    full = ssp._partial(ssp.strict_syntax_pipelines_resource(lambda: [], nextflow_version="x", nextflow_sha="y"), False)
    filtered = ssp._partial(
        ssp.strict_syntax_pipelines_resource(lambda: [], nextflow_version="x", nextflow_sha="y"), True
    )
    assert full.write_disposition == "replace"
    assert filtered.write_disposition == "merge"


def test_fresh_runners_restore_results_and_still_write_history(tmp_path, monkeypatch):
    from nf_core_stats.strict_syntax import pipelines

    db = tmp_path / "stats.duckdb"
    clones = []
    version = "1"
    head = "abc"
    monkeypatch.setattr(ssp, "get_nextflow_version", lambda: version)
    monkeypatch.setattr(ssp, "get_nextflow_sha", lambda: "upstream")
    monkeypatch.setattr(ssp, "fetch_pipelines", lambda: [dict(name="demo", full_name="nf-core/demo", html_url="url")])
    monkeypatch.setattr(pipelines, "get_remote_head_sha", lambda url: head)
    monkeypatch.setattr(pipelines, "get_local_commit_hash", lambda path: head)
    monkeypatch.setattr(pipelines, "clone_pipeline", lambda repo: clones.append("demo") or tmp_path)
    monkeypatch.setattr(pipelines, "lint_component", lambda path: {"warnings": [{"message": "warning"}]})
    monkeypatch.setattr(pipelines, "test_prints_help", lambda path: (True, "usage"))
    monkeypatch.setattr(ssp, "get_remote_commit_hash", lambda *_: "module-head")
    monkeypatch.setattr(ssp, "clone_modules_repo", lambda path: clones.append("modules") or "module-head")
    monkeypatch.setattr(
        ssp,
        "lint_components",
        lambda kind, names, **kwargs: [dict(name=kind, html_url="url", errors=2, warnings=0, parse_error=False)],
    )

    def run(runner, **kwargs):
        pipeline = dlt.pipeline(
            pipeline_name="strict_syntax_pipeline",
            pipelines_dir=str(tmp_path / runner),
            destination=dlt.destinations.duckdb(str(db)),
            dataset_name="strict_syntax",
        )
        pipeline.run(ssp.strict_syntax_source(**kwargs))

    run("seed")
    assert sorted(clones) == ["demo", "modules"]
    clones.clear()
    with duckdb.connect(str(db)) as conn:
        for kind in ("pipelines", "modules", "subworkflows", "history"):
            conn.execute(f"delete from strict_syntax.strict_syntax_{kind}")
    run("fresh")
    assert not clones
    with duckdb.connect(str(db)) as conn:
        assert conn.sql("select warnings, help_output from strict_syntax.strict_syntax_pipelines").fetchall() == [
            (1, "usage")
        ]
        for kind in ("modules", "subworkflows"):
            assert conn.sql(f"select errors, commit_sha from strict_syntax.strict_syntax_{kind}").fetchall() == [
                (2, "module-head")
            ]
        assert conn.sql(
            "select component_type, total_errors from strict_syntax.strict_syntax_history order by 1"
        ).fetchall() == [("modules", 2), ("pipelines", 0), ("subworkflows", 2)]

    head = "def"
    run("changed")
    assert clones == ["demo"]
    clones.clear()
    version = "2"
    run("upgrade")
    assert sorted(clones) == ["demo", "modules"]
    clones.clear()
    run("forced", no_cache=True)
    assert sorted(clones) == ["demo", "modules"]


def test_run_drops_the_superseded_modules_snapshot(tmp_path, monkeypatch):
    # The old per-repo snapshot duplicated every module's lint output in dlt state.
    monkeypatch.setattr(ssp, "get_nextflow_version", lambda: "1")
    monkeypatch.setattr(ssp, "get_nextflow_sha", lambda: "upstream")
    monkeypatch.setattr(ssp, "get_remote_commit_hash", lambda *_: "module-head")
    monkeypatch.setattr(ssp, "clone_modules_repo", lambda path: "module-head")
    monkeypatch.setattr(
        ssp,
        "lint_components",
        lambda kind, names, **kwargs: [dict(name=kind, html_url="url", errors=0, warnings=0, parse_error=False)],
    )
    pipeline = dlt.pipeline(
        pipeline_name="strict_syntax_pipeline",
        pipelines_dir=str(tmp_path / "runner"),
        destination=dlt.destinations.duckdb(str(tmp_path / "stats.duckdb")),
        dataset_name="strict_syntax",
    )
    source = ssp.strict_syntax_source(skip_pipelines=True)
    with pipeline.managed_state() as state:
        state.setdefault("sources", {}).setdefault(source.name, {})["modules_snapshot"] = {"modules": {"x": {}}}

    pipeline.run(source)

    source_state = pipeline.state["sources"][source.name]
    assert "modules_snapshot" not in source_state
    assert set(source_state["component_snapshots"]) == {"modules", "subworkflows"}
