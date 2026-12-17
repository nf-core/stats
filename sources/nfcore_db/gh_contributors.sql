USE nf_core_stats_bot;

SELECT
    p.category AS contribution_type,
    cs.author,
    ARG_MAX(cs.avatar_url, cs.week_date) AS avatar_url,
    SUM(cs.week_commits) AS total_sum_commits,
    SUM(cs.week_additions) AS total_sum_additions,
    SUM(cs.week_deletions) AS total_sum_deletions,
    MIN(cs.week_date) FILTER (WHERE cs.week_commits > 0) AS first_commit_week,
    MAX(cs.week_date) FILTER (WHERE cs.week_commits > 0) AS last_commit_week
FROM github.contributor_stats cs
INNER JOIN github.nfcore_pipelines p ON cs.pipeline_name = p.name
WHERE p.category IN ('pipeline', 'core')
GROUP BY p.category, cs.author
ORDER BY contribution_type, total_sum_commits DESC;
