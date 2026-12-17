-- Use the same non-archived pipeline population and release dates as the detail page.
SELECT
    date AS week,
    in_development + released AS num_pipelines,
    released
FROM nfcore_db.pipeline_numbers
ORDER BY week DESC
