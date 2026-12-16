---
title: GitHub
sidebar_position: 2
queries:
  - code/growth_gh_commits.sql
---

## GitHub organisation members

We use GitHub to manage all of the code written for nf-core. It's a fantastic platform and provides a huge number of tools. We have a GitHub organisation called nf-core which anyone can join: drop us a note here or anywhere and we'll send you an invite.

It's not required to be a member of the nf-core GitHub organisation to contribute. However, members get the nf-core logo listed on their profile page and full write-access to all nf-core repositories.

```github_members
select * from community_github_members order by 1 desc
```

<AreaChart
    data={github_members}
    x=timestamp
    y=total_github_members
/>

> By default, organisation membership is private. This is why you'll see a lower number if you visit the nf-core organisation page and are not a member.

## GitHub Contributors

Anybody can fork nf-core repositories and open a pull-request. Here we count how many different people have contributed at least one commit to an nf-core repository, or created or commented on an issue or pull-request.

```contributors_over_time
with all_timestamps as (
  select distinct timestamp
  from community_github_contributors
  order by timestamp
),
cumulative_contributors as (
  select
    t.timestamp,
    count(distinct c.username) as number_of_contributors
  from all_timestamps t
  left join community_github_contributors c
    on c.timestamp <= t.timestamp
  group by t.timestamp
)
select
  timestamp,
  number_of_contributors
from cumulative_contributors
order by timestamp
```

<AreaChart
data={contributors_over_time}
x=timestamp
y=number_of_contributors
title="GitHub contributors, running total">
<ReferenceLine data={hackathons} x=start_date color=accent lineWidth=1.5 hideValue=true/>
</AreaChart>

### Commits and issues

Running totals of commits and issues across all nf-core repositories. The dashed blue lines on these charts mark the start of [nf-core hackathons](https://nf-co.re/events), listed below.

```sql hackathons
select
    cast(start_date as date) as start_date,
    name
from events.nfcore_events
where event_type = 'hackathon'
  and cast(start_date as date) <= current_date
```

```sql issues_total
select week, opened_total
from nfcore_db.issue_backlog
where type = 'issue'
order by week
```

<Tabs>

<Tab label="Commits">

<AreaChart
data={code_growth_gh_commits}
x=month
y=num_commits
title="Commits, running total"
yAxisTitle="Commits">
<ReferenceLine data={hackathons} x=start_date color=accent lineWidth=1.5 hideValue=true/>
</AreaChart>

</Tab>

<Tab label="Issues">

<AreaChart
data={issues_total}
x=week
y=opened_total
title="Issues opened, running total"
yAxisTitle="Issues">
<ReferenceLine data={hackathons} x=start_date color=accent lineWidth=1.5 hideValue=true/>
</AreaChart>

</Tab>

</Tabs>

For open and closed issues over time, see the [Issues](/code/issues) page.

#### nf-core hackathons

```sql hackathon_list
select
    cast(start_date as date) as start_date,
    cast(end_date as date) as end_date,
    name,
    url
from events.nfcore_events
where event_type = 'hackathon'
order by start_date desc
```

<DataTable data={hackathon_list} link=url rows=10>
    <Column id="start_date" title="Start" fmt="d mmm yyyy"/>
    <Column id="end_date" title="End" fmt="d mmm yyyy"/>
    <Column id="name" title="Event"/>
</DataTable>

Event dates come from the [nf-core events page](https://nf-co.re/events). To add an event, add a row to `sources/events/nfcore_events.csv`.
