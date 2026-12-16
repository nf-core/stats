USE nf_core_stats_bot;

SELECT
    t.pipeline_name,
    p.category,
    t.timestamp,
    t.views,
    t.views_uniques,
    t.clones,
    t.clones_uniques
FROM github.traffic_stats t
INNER JOIN github.nfcore_pipelines p
ON t.pipeline_name = p.name
