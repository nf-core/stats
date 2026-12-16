---
title: Pipeline traffic
---

```sql pipeline_info
select *
from nfcore_db.nfcore_pipelines
where name = '${params.pipeline}'
```

```sql pipeline_daily
select
    timestamp,
    views,
    views_uniques,
    clones,
    clones_uniques
from nfcore_db.traffic_stats_raw
where pipeline_name = '${params.pipeline}'
order by timestamp
```

{#if pipeline_daily.length === 0}

# {params.pipeline}

<Alert status="warning">
We have no traffic data for a repository called <b>{params.pipeline}</b>. It may not be an nf-core pipeline, or GitHub may not share its traffic with us. Pick one from the <a href="/code/pipeline_downloads">Pipeline Downloads</a> page.
</Alert>

{:else}

# nf-core/{params.pipeline}

[View on GitHub ↗](https://github.com/nf-core/{params.pipeline}) · [All pipeline downloads](/code/pipeline_downloads) · [Repository Traffic](/code/repo_traffic)

```sql pipeline_totals
select
    sum(views) as views,
    sum(views_uniques) as views_uniques,
    sum(clones) as clones,
    sum(clones_uniques) as clones_uniques,
    min(timestamp) as first_day
from ${pipeline_daily}
```

<BigValue data={pipeline_totals} value=views title="Total views" fmt=num0/>
<BigValue data={pipeline_totals} value=views_uniques title="Unique views" fmt=num0/>
<BigValue data={pipeline_totals} value=clones title="Total clones" fmt=num0/>
<BigValue data={pipeline_totals} value=clones_uniques title="Unique clones" fmt=num0/>

Totals since <Value data={pipeline_totals} column=first_day fmt="mmm yyyy"/>. GitHub keeps only 14 days of traffic, so days we did not collect are missing, including the outage from 24 January 2024 to 9 June 2025.

```sql releases
select first_release_date as date, 'First release' as label
from ${pipeline_info}
where first_release_date is not null
union all
select last_release_date as date, 'Latest release' as label
from ${pipeline_info}
where number_of_releases > 1
```

```sql weekly
-- one row per week and metric, with nulls for weeks without data so the lines break there
with weeks as (
    select unnest(generate_series(
        date_trunc('week', min(timestamp)),
        date_trunc('week', max(timestamp)),
        interval 1 week
    )) as week
    from ${pipeline_daily}
),
per_week as (
    select
        date_trunc('week', timestamp) as week,
        sum(views_uniques) as views_uniques,
        sum(clones_uniques) as clones_uniques
    from ${pipeline_daily}
    group by 1
)
select w.week, p.views_uniques as value, 'Unique views' as metric
from weeks w left join per_week p on p.week = w.week
union all
select w.week, p.clones_uniques as value, 'Unique clones' as metric
from weeks w left join per_week p on p.week = w.week
order by week
```

## Views and clones per week

<LineChart
data={weekly}
x=week
y=value
series=metric
yAxisTitle="Per week">
<ReferenceArea xMin='2024-01-24' xMax='2025-06-09' label="Data outage" color="gray"/>
<ReferenceLine data={releases} x=date label=label color="accent" hideValue=true/>
</LineChart>

## Compared with the average nf-core pipeline

Unique clones per week for this pipeline, next to the mean across all nf-core pipelines that had traffic that week.

```sql comparison
with per_pipeline as (
    select
        pipeline_name,
        date_trunc('week', timestamp) as week,
        sum(clones_uniques) as clones_uniques
    from nfcore_db.traffic_stats_raw
    where category = 'pipeline'
    group by 1, 2
),
weeks as (
    select unnest(generate_series(min(week), max(week), interval 1 week)) as week
    from per_pipeline
),
average as (
    select week, avg(clones_uniques) as value
    from per_pipeline
    group by week
)
select w.week, a.value, 'nf-core average' as series
from weeks w left join average a on a.week = w.week
union all
select w.week, p.clones_uniques as value, '${params.pipeline}' as series
from weeks w
left join per_pipeline p on p.week = w.week and p.pipeline_name = '${params.pipeline}'
order by week
```

<LineChart
data={comparison}
x=week
y=value
series=series
yAxisTitle="Unique clones per week">
<ReferenceArea xMin='2024-01-24' xMax='2025-06-09' label="Data outage" color="gray"/>
</LineChart>

## Daily activity

<CalendarHeatmap
data={pipeline_daily}
date=timestamp
value=clones_uniques
title="Unique clones per day"
legend=true
/>

<CalendarHeatmap
data={pipeline_daily}
date=timestamp
value=views_uniques
title="Unique views per day"
legend=true
/>

{/if}
