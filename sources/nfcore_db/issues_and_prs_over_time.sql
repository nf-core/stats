USE nf_core_stats_bot;

-- Current status by creation week, not a rolling average or a historical backlog.
SELECT
    DATE_TRUNC('week', created_at) AS timestamp,
    issue_type AS type,
    COUNT(closed_at) AS closed_merged,
    COUNT(*) - COUNT(closed_at) AS open
FROM github.issue_stats
WHERE created_at IS NOT NULL
GROUP BY ALL
ORDER BY type, timestamp;
