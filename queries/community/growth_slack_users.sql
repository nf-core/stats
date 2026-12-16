SELECT
    DATE_TRUNC('month', timestamp) AS month,
    ARG_MAX(value, timestamp) AS members
FROM nfcore_db.slack_users
WHERE timestamp >= '2020-01-01' AND category = 'active_users'
GROUP BY 1
ORDER BY month DESC
