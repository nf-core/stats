-- Daily traffic totals across all nf-core repositories, from traffic_stats_raw.
--
-- No traffic data was collected from 2024-01-24 to 2025-06-09. Days in that window
-- without real data are filled with a straight line between the average of the 28 days
-- before the gap and the 28 days after it, and flagged with is_estimate = true so charts
-- can show them apart and tables can leave them out.

WITH daily AS (
    SELECT
        CAST(timestamp AS DATE) AS day,
        SUM(views) AS views,
        SUM(views_uniques) AS views_uniques,
        SUM(clones) AS clones,
        SUM(clones_uniques) AS clones_uniques
    FROM nfcore_db.traffic_stats_raw
    GROUP BY 1
),

outage AS (
    SELECT
        DATE '2024-01-24' AS start_day,
        DATE '2025-06-09' AS end_day
),

before_gap AS (
    SELECT
        MAX(day) AS anchor_day,
        AVG(views) AS views,
        AVG(views_uniques) AS views_uniques,
        AVG(clones) AS clones,
        AVG(clones_uniques) AS clones_uniques
    FROM daily, outage
    WHERE day < start_day AND day >= start_day - INTERVAL 28 DAY
),

after_gap AS (
    SELECT
        MIN(day) AS anchor_day,
        AVG(views) AS views,
        AVG(views_uniques) AS views_uniques,
        AVG(clones) AS clones,
        AVG(clones_uniques) AS clones_uniques
    FROM daily, outage
    WHERE day > end_day AND day <= end_day + INTERVAL 28 DAY
),

estimate_days AS (
    SELECT CAST(UNNEST(generate_series(start_day, end_day, INTERVAL 1 DAY)) AS DATE) AS day
    FROM outage
),

estimates AS (
    SELECT
        e.day,
        -- position of the day between the two anchors, from 0 to 1
        date_diff('day', b.anchor_day, e.day) / date_diff('day', b.anchor_day, a.anchor_day) AS t,
        b.views + (a.views - b.views) * t AS views,
        b.views_uniques + (a.views_uniques - b.views_uniques) * t AS views_uniques,
        b.clones + (a.clones - b.clones) * t AS clones,
        b.clones_uniques + (a.clones_uniques - b.clones_uniques) * t AS clones_uniques
    FROM estimate_days e, before_gap b, after_gap a
    WHERE e.day NOT IN (SELECT day FROM daily)
      AND b.anchor_day IS NOT NULL
      AND a.anchor_day IS NOT NULL
)

SELECT
    CAST(day AS TIMESTAMP) AS timestamp,
    views AS sum_total_views,
    views_uniques AS sum_total_views_unique,
    clones AS sum_total_clones,
    clones_uniques AS sum_total_clones_unique,
    false AS is_estimate
FROM daily

UNION ALL

SELECT
    CAST(day AS TIMESTAMP) AS timestamp,
    ROUND(views) AS sum_total_views,
    ROUND(views_uniques) AS sum_total_views_unique,
    ROUND(clones) AS sum_total_clones,
    ROUND(clones_uniques) AS sum_total_clones_unique,
    true AS is_estimate
FROM estimates

ORDER BY timestamp ASC
