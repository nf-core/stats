import dlt

from nf_core_stats.publications import parse_publications_mdx, publications_source

MDX = """---
title: Publications
---

# The nf-core project

:::tip{.fa-newspaper title="The nf-core framework for community-curated bioinformatics pipelines"}

<Altmetric doi="10.1038/s41587-020-0439-x" />
Philip Ewels et al.

[_Nat Biotechnology_ (2020)](https://www.nature.com/articles/s41587-020-0439-x);
doi: [10.1038/s41587-020-0439-x](https://doi.org/10.1038/s41587-020-0439-x)
:::

:::tip{.fa-newspaper title="The nf-core framework (preprint)"}

<Altmetric doi="10.1101/610741" />
doi: [10.1101/610741](https://doi.org/10.1101/610741)
:::

# Pipeline publications

### [nf-core/eager](https://nf-co.re/eager)

:::tip{.fa-newspaper title="Reproducible, portable, and efficient ancient genome reconstruction"}

<Altmetric doi="10.7717/PEERJ.10947" />
doi: [10.7717/peerj.10947](https://doi.org/10.7717/peerj.10947)
:::

### [nf-core/coproid](https://nf-co.re/coproid)

:::tip{.fa-newspaper title="Shared paper"}

<Altmetric doi="10.7717/peerj.10947" />
:::

### [nf-core/nanostring](https://nf-co.re/nanostring)

:::tip{.fa-newspaper title="An analysis pipeline for Nanostring nCounter expression data."}

<Altmetric doi="10.1093/bioinformatics/btae019/7517109" />
:::
"""


def _work(doi, work_id, cited, years):
    return {
        "id": work_id,
        "doi": f"https://doi.org/{doi}",
        "title": f"OpenAlex title {work_id}",
        "publication_date": "2020-02-13",
        "publication_year": 2020,
        "type": "article",
        "cited_by_count": cited,
        "counts_by_year": [{"year": y, "cited_by_count": c} for y, c in years],
        "primary_location": {"source": {"display_name": "Nature Biotechnology"}},
    }


def test_parse_sections_pipelines_and_titles():
    listed = {p.doi: p for p in parse_publications_mdx(MDX)}
    assert list(listed) == [
        "10.1038/s41587-020-0439-x",
        "10.1101/610741",
        "10.7717/peerj.10947",
        "10.1093/bioinformatics/btae019/7517109",
    ]
    assert listed["10.1038/s41587-020-0439-x"].section == "The nf-core project"
    assert listed["10.1038/s41587-020-0439-x"].pipelines == []
    assert listed["10.1101/610741"].title == "The nf-core framework (preprint)"
    # Case-folded, deduplicated, and credited to both pipelines that list it.
    assert listed["10.7717/peerj.10947"].pipelines == ["eager", "coproid"]
    assert listed["10.7717/peerj.10947"].section == "Pipeline publications"


def test_source_rows():
    main = _work("10.1038/s41587-020-0439-x", "W1", 4439, [(2025, 1281), (2026, 1624)])
    works = {
        "10.1038/s41587-020-0439-x": main,
        # The preprint resolves to the merged published work: same OpenAlex id.
        "10.1101/610741": main,
        "10.7717/peerj.10947": _work("10.7717/peerj.10947", "W2", 208, [(2026, 50)]),
    }
    pipeline = dlt.pipeline(
        pipeline_name="test_publications", destination="duckdb", dataset_name="citations", dev_mode=True
    )
    pipeline.run(publications_source(mdx_text=MDX, works=works), destination=dlt.destinations.duckdb(":pipeline:"))

    with pipeline.sql_client() as client:
        pubs = client.execute_sql("select doi, openalex_id, cited_by_count, title from publications order by doi")
        by_year = client.execute_sql("select count(*) from publication_citations_by_year")[0][0]
        links = client.execute_sql("select doi, pipeline from publication_pipelines order by pipeline")
        snapshots = client.execute_sql("select count(*) from publication_citation_snapshots")[0][0]

    assert len(pubs) == 4
    missing = [row for row in pubs if row[1] is None]
    # Not in OpenAlex: kept, with the title from the page and no citation count.
    assert missing == [
        (
            "10.1093/bioinformatics/btae019/7517109",
            None,
            None,
            "An analysis pipeline for Nanostring nCounter expression data.",
        )
    ]
    assert by_year == 5
    assert links == [
        ("10.7717/peerj.10947", "coproid"),
        ("10.7717/peerj.10947", "eager"),
        ("10.1093/bioinformatics/btae019/7517109", "nanostring"),
    ]
    assert snapshots == 3
