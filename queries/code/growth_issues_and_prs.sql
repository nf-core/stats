SELECT
    week,
    COALESCE(MAX(open_backlog) FILTER (WHERE type = 'issue'), 0) AS open_issues,
    COALESCE(MAX(open_backlog) FILTER (WHERE type = 'pr'), 0) AS open_prs
FROM nfcore_db.issue_backlog
GROUP BY week
ORDER BY week DESC
