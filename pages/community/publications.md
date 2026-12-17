---
title: Publications
sidebar_position: 4
---

Papers about nf-core, Nextflow and nf-core pipelines, as listed on [nf-co.re/publications](https://nf-co.re/publications). Citation counts come from [OpenAlex](https://openalex.org) and refresh daily. A preprint and its published paper count as one paper. To add a paper, edit the [publications page](https://github.com/nf-core/website/blob/main/sites/main-site/src/content/about/publications.mdx).

```sql totals
select
    count(*) as papers,
    count(*) filter (where section = 'Pipeline publications') as pipeline_papers,
    sum(cited_by_count) as citations
from nfcore_db.publications
```

<BigValue data={totals} value=papers title="Papers" />
<BigValue data={totals} value=pipeline_papers title="Pipeline papers" />
<BigValue data={totals} value=citations title="Total citations" fmt=num0 />

## Citations per year

```sql citations_by_year
select year::int::varchar as year, section, citations
from nfcore_db.publication_citations_by_year
order by year
```

<BarChart
data={citations_by_year}
x=year
y=citations
series=section
sort=false
seriesOrder={['The nf-core project', 'Nextflow', 'Nextflow ecosystem', 'Pipeline publications']}
title="Citations received per year"
subtitle="The current year is partial"
/>

## Papers per year

```sql papers_by_year
select publication_year::int::varchar as year, section, count(*) as papers
from nfcore_db.publications
where publication_year is not null
group by all
order by year
```

<BarChart
data={papers_by_year}
x=year
y=papers
series=section
sort=false
seriesOrder={['The nf-core project', 'Nextflow', 'Nextflow ecosystem', 'Pipeline publications']}
title="Papers published per year"
/>

## Top journals

```sql journals
select journal, count(*) as papers, sum(cited_by_count) as citations
from nfcore_db.publications
where journal is not null
group by journal
order by papers desc, citations desc
```

<BarChart data={journals} x=journal y=papers swapXY=true title="Papers per journal" />

## All papers

```sql papers
select title, section, pipelines, journal, publication_year, cited_by_count, link
from nfcore_db.publications
order by cited_by_count desc nulls last
```

<DataTable data={papers} search=true rows=20>
    <Column id=title wrap=true />
    <Column id=pipelines />
    <Column id=journal />
    <Column id=publication_year title="Year" fmt=id />
    <Column id=cited_by_count title="Citations" contentType=colorscale />
    <Column id=link contentType=link linkLabel="DOI" />
</DataTable>
