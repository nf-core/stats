---
title: Issues
sidebar_position: 3
---

# GitHub Issues

GitHub issues can be created to log feature requests, bug reports or questions.

```sql issue_backlog
select week, opened_total, closed_total, open_backlog, opened_this_week, closed_this_week
from nfcore_db.issue_backlog
where type = 'issue'
order by week
```

```sql issues_latest
select * from ${issue_backlog} order by week desc limit 1
```

<BigValue data={issues_latest} value=open_backlog title="Open issues now" fmt=num0/>
<BigValue data={issues_latest} value=opened_total title="Issues opened, all time" fmt=num0/>
<BigValue data={issues_latest} value=closed_total title="Issues closed, all time" fmt=num0/>

## Open issues over time

How many issues were open across all nf-core repositories at the end of each week. A rising line means issues are opened faster than they are closed.

<AreaChart
data={issue_backlog}
x=week
y=open_backlog
title="Open issue backlog"
yAxisTitle="Open issues"
/>

## Issues opened and closed

<Tabs>

<Tab label="Running total">

The total number of issues ever opened and ever closed. The gap between the two lines is the backlog above.

<LineChart
data={issue_backlog}
x=week
y={["opened_total", "closed_total"]}
title="Issues opened and closed, running total"
yAxisTitle="Issues"
/>

</Tab>

<Tab label="Per week">

<BarChart
data={issue_backlog}
x=week
y={["opened_this_week", "closed_this_week"]}
type=grouped
title="Issues opened and closed per week"
yAxisTitle="Issues"
/>

</Tab>

</Tabs>

## Issue Response Times

A sign of an active community is a quick response time to issues. Here we see a frequency histogram of how long it takes to respond to and close issues.

The histogram below shows the distribution of response times split between pipeline repositories and core infrastructure repositories. Pipeline repos are those listed in the nf-core pipelines registry, while core repos include tools, website, and other infrastructure. This comparison helps identify if there are different response patterns between the scientific pipelines and the supporting infrastructure.

```sql issues_response_time
select *
from nfcore_db.response_times
where type = 'issue'
```

<BarChart
data={issues_response_time}
x=label
y={["pipeline_time_to_close", "core_time_to_close"]}
sort=false
type=grouped
title="GitHub Issue Response Time by Repository Type"
subtitle="Distribution of close times for pipeline repos vs core infrastructure repos"
yAxisTitle="Percentage of Issues"
yFmt=pct
xType="category"
xGridLines=true
xLabelWrap=true
legendPosition="bottom"
/>
