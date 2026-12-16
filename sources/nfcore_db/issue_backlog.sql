USE nf_core_stats_bot;

-- Weekly running totals of issues and PRs across all nf-core repositories:
-- how many had been opened and closed by the end of each week, and how many
-- were still open then (the backlog).
WITH opened AS (
    SELECT issue_type AS type, DATE_TRUNC('week', created_at) AS week, COUNT(*) AS n
    FROM github.issue_stats
    WHERE created_at IS NOT NULL
    GROUP BY ALL
),

closed AS (
    SELECT issue_type AS type, DATE_TRUNC('week', closed_at) AS week, COUNT(*) AS n
    FROM github.issue_stats
    WHERE closed_at IS NOT NULL
    GROUP BY ALL
),

weeks AS (
    SELECT t.type, UNNEST(GENERATE_SERIES(
        (SELECT MIN(week) FROM opened),
        DATE_TRUNC('week', CURRENT_DATE)::TIMESTAMPTZ,
        INTERVAL 1 WEEK
    )) AS week
    FROM (SELECT DISTINCT type FROM opened) t
),

weekly AS (
    SELECT
        w.type,
        w.week,
        COALESCE(o.n, 0) AS opened_this_week,
        COALESCE(c.n, 0) AS closed_this_week
    FROM weeks w
    LEFT JOIN opened o ON o.type = w.type AND o.week = w.week
    LEFT JOIN closed c ON c.type = w.type AND c.week = w.week
)

SELECT
    type,
    CAST(week AS DATE) AS week,
    opened_this_week,
    closed_this_week,
    CAST(SUM(opened_this_week) OVER (PARTITION BY type ORDER BY week) AS BIGINT) AS opened_total,
    CAST(SUM(closed_this_week) OVER (PARTITION BY type ORDER BY week) AS BIGINT) AS closed_total,
    CAST(SUM(opened_this_week - closed_this_week) OVER (PARTITION BY type ORDER BY week) AS BIGINT) AS open_backlog
FROM weekly
ORDER BY type, week
