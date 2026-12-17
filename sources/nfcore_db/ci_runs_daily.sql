USE nf_core_stats_bot;

-- Completed GitHub Actions workflow runs per day across every non-archived nf-core repo.
-- hours is wall-clock run time (run start to last update), not billed job minutes.
-- pass_rate ignores cancelled and skipped runs.
SELECT
    created_at::date AS day,
    count(*) AS runs,
    count(*) FILTER (WHERE conclusion = 'success') AS succeeded,
    count(*) FILTER (WHERE conclusion = 'failure') AS failed,
    count(*) FILTER (WHERE conclusion NOT IN ('success', 'failure')) AS other,
    sum(duration_seconds) / 3600 AS hours,
    count(*) FILTER (WHERE conclusion = 'success')
    / nullif(count(*) FILTER (WHERE conclusion IN ('success', 'failure')), 0) AS pass_rate
FROM github.workflow_runs
GROUP BY day
ORDER BY day

-- "day","runs","succeeded","failed","other","hours","pass_rate"
