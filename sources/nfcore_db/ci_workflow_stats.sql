USE nf_core_stats_bot;

-- Per repository and workflow, over the last 30 complete days: runs, pass rate and run time.
-- Durations are wall-clock per run, not billed job minutes.
SELECT
    repo,
    workflow_name,
    count(*) AS runs,
    count(*) FILTER (WHERE conclusion = 'success')
    / nullif(count(*) FILTER (WHERE conclusion IN ('success', 'failure')), 0) AS pass_rate,
    median(duration_seconds) / 60 AS median_minutes,
    sum(duration_seconds) / 3600 AS hours
FROM github.workflow_runs
WHERE created_at >= current_date - INTERVAL 30 DAY
    AND created_at < current_date
GROUP BY repo, workflow_name
ORDER BY hours DESC NULLS LAST

-- "repo","workflow_name","runs","pass_rate","median_minutes","hours"
