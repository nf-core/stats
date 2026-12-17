select
    date_trunc('month', timestamp) as month,
    arg_max(total_github_members, timestamp) as members,
    lag(arg_max(total_github_members, timestamp)) over (order by date_trunc('month', timestamp)) as prev_month_members,
    round(cast((arg_max(total_github_members, timestamp) / nullif(lag(arg_max(total_github_members, timestamp)) over (order by date_trunc('month', timestamp)), 0) - 1) as numeric), 1) as growth_rate
from nfcore_db.community_github_members
group by date_trunc('month', timestamp)
order by date_trunc('month', timestamp) desc
