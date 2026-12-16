---
title: Pipeline Downloads
sidebar_position: 11
---

Nextflow clones a pipeline's GitHub repository every time someone runs `nextflow pull` or launches a pipeline they don't have locally, so **unique clones** are the closest measure we have of pipeline downloads. They undercount: GitHub counts one clone per machine per day, cached copies don't show up, and we have no data from 24 January 2024 to 9 June 2025.

```sql weekly_clones
select
    pipeline_name,
    date_trunc('week', timestamp) as week,
    sum(clones_uniques) as clones_uniques
from nfcore_db.traffic_stats_raw
where category = 'pipeline'
group by 1, 2
```

```sql downloads
with recent as (
    select max(timestamp) as last_day from nfcore_db.traffic_stats_raw
)
select
    t.pipeline_name as pipeline,
    '/code/pipelines/' || t.pipeline_name as detail_link,
    sum(case when t.timestamp > r.last_day - interval 28 day then t.clones_uniques else 0 end) as last_28_days,
    sum(t.clones_uniques) as all_time,
    min(t.timestamp) as since
from nfcore_db.traffic_stats_raw t, recent r
where t.category = 'pipeline'
group by t.pipeline_name
order by last_28_days desc
```

## Top pipelines per week

The five pipelines with the most unique clones in the last 28 days, week by week. The table below has every pipeline.

```sql top_weekly
-- every week for each top pipeline, null where there is no data, so the lines break in gaps
with top as (
    select pipeline as pipeline_name from ${downloads} order by last_28_days desc limit 5
),
weeks as (
    select unnest(generate_series(min(week), max(week), interval 1 week)) as week
    from ${weekly_clones}
)
select w.week, t.pipeline_name, c.clones_uniques
from weeks w
cross join top t
left join ${weekly_clones} c on c.week = w.week and c.pipeline_name = t.pipeline_name
order by w.week
```

<LineChart
data={top_weekly}
x=week
y=clones_uniques
series=pipeline_name
yAxisTitle="Unique clones per week"
colorPalette={["#53A451", "#215EBE", "#ffc107", "#C2410C", "#7C3AED"]}>
<ReferenceArea xMin='2024-01-24' xMax='2025-06-09' label="Data outage" color="gray"/>
</LineChart>

## All pipelines

Click a pipeline for its own traffic page, for example [nf-core/rnaseq](/code/pipelines/rnaseq).

<DataTable data={downloads} link=detail_link search=true rows=20>
    <Column id="pipeline" title="Pipeline" align="left"/>
    <Column id="last_28_days" title="Unique clones, last 28 days" align="right" contentType=bar/>
    <Column id="all_time" title="Unique clones, all time" align="right"/>
    <Column id="since" title="Data since" align="right" fmt="mmm yyyy"/>
</DataTable>

<details>
<summary>Every pipeline traffic page</summary>

{#each downloads as row}<a href={row.detail_link}>{row.pipeline}</a> · {/each}

</details>
