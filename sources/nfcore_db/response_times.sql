USE nf_core_stats_bot;

-- Combined PR and Issue response times histogram data split by repo type
WITH time_bins AS (
  SELECT * FROM VALUES
    ('1 hour', 0, 3600),
    ('2 hours', 3600, 7200),
    ('3 hours', 7200, 10800),
    ('4 hours', 10800, 14400),
    ('5 hours', 14400, 18000),
    ('6 hours', 18000, 21600),
    ('12 hours', 21600, 43200),
    ('1 day', 43200, 86400),
    ('2 days', 86400, 172800),
    ('3 days', 172800, 259200),
    ('4 days', 259200, 345600),
    ('5 days', 345600, 432000),
    ('6 days', 432000, 518400),
    ('7 days', 518400, 604800),
    ('14 days', 604800, 1209600),
    ('1 month', 1209600, 2678400),
    ('6 months', 2678400, 15811200),
    ('1 year', 15811200, 31536000),
    ('Over 1 year', 31536000, NULL)
  AS t(label, min_seconds, max_seconds)
),

-- Keep all bins, even when a repository category has no closed items.
bin_counts AS (
  SELECT
    b.label,
    t.type,
    b.min_seconds,
    COUNT(*) FILTER (WHERE p.category = 'pipeline') AS pipelines,
    COUNT(*) FILTER (WHERE p.category = 'core') AS core
  FROM time_bins b
  CROSS JOIN (VALUES ('issue'), ('pr')) AS t(type)
  LEFT JOIN github.issue_stats i
    ON i.issue_type = t.type
    AND (i.closed_wait_seconds > b.min_seconds OR (b.min_seconds = 0 AND i.closed_wait_seconds = 0))
    AND (b.max_seconds IS NULL OR i.closed_wait_seconds <= b.max_seconds)
  LEFT JOIN github.nfcore_pipelines p ON i.pipeline_name = p.name
  GROUP BY b.label, t.type, b.min_seconds
)

SELECT
  label,
  type,
  min_seconds,
  ROUND(pipelines / NULLIF(SUM(pipelines) OVER (PARTITION BY type), 0), 6) AS pipeline_time_to_close,
  ROUND(core / NULLIF(SUM(core) OVER (PARTITION BY type), 0), 6) AS core_time_to_close
FROM bin_counts
ORDER BY type, min_seconds;
