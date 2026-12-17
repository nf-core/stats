---
title: CI
sidebar_position: 8
---

# GitHub Actions

Every completed GitHub Actions workflow run in the non-archived nf-core repositories. Run time is wall-clock, from when a run starts to when it finishes. It is not billed minutes, which add up every job of a run separately, so a run with a test matrix counts once here. Pass rate leaves out cancelled and skipped runs.

```sql totals
select
    min(day) as since,
    sum(runs) as runs,
    sum(hours) as hours,
    sum(hours) / 24 as days,
    sum(succeeded) / nullif(sum(succeeded) + sum(failed), 0) as pass_rate
from nfcore_db.ci_runs_daily
```

<BigValue data={totals} value=runs title="Workflow runs" fmt=num0 />
<BigValue data={totals} value=hours title="Hours of CI" fmt=num0 />
<BigValue data={totals} value=days title="Days of CI" fmt=num1 />
<BigValue data={totals} value=pass_rate title="Pass rate" fmt=pct0 />

Collected since <Value data={totals} column=since fmt=longdate />.

```sql daily
select
    day,
    succeeded as "Succeeded",
    failed as "Failed",
    other as "Cancelled or skipped",
    hours,
    sum(hours) over (order by day) as cumulative_hours,
    pass_rate
from nfcore_db.ci_runs_daily
order by day
```

<Tabs>

<Tab label="Runs per day">

<BarChart
data={daily}
x=day
y={["Succeeded", "Failed", "Cancelled or skipped"]}
title="Completed workflow runs per day"
/>

</Tab>

<Tab label="Hours">

<LineChart data={daily} x=day y=cumulative_hours title="Cumulative hours of CI" yAxisTitle="Hours" />

<BarChart data={daily} x=day y=hours title="Hours of CI per day" />

</Tab>

<Tab label="Pass rate">

<LineChart data={daily} x=day y=pass_rate yFmt=pct0 title="Daily pass rate" />

</Tab>

</Tabs>

## Workflows, last 30 days

```sql workflows
select repo, workflow_name, runs, pass_rate, median_minutes, hours
from nfcore_db.ci_workflow_stats
order by hours desc nulls last
```

<DataTable data={workflows} search=true rows=20>
    <Column id=repo />
    <Column id=workflow_name title="Workflow" />
    <Column id=runs />
    <Column id=pass_rate title="Pass rate" fmt=pct0 contentType=colorscale />
    <Column id=median_minutes title="Median minutes" fmt=num1 />
    <Column id=hours title="Hours" fmt=num1 />
</DataTable>
