USE nf_core_stats_bot;

-- Papers listed on nf-co.re/publications, one row per paper.
-- OpenAlex merges a preprint into its published version, so both DOIs share one
-- openalex_id: group on it so a paper is not counted twice. DOIs that OpenAlex does not
-- know keep their own row, with no citation count.
WITH listed AS (
    SELECT
        p.*,
        coalesce(p.openalex_id, p.doi) AS work_id,
        (
            SELECT string_agg('nf-core/' || pp.pipeline, ', ' ORDER BY pp.pipeline)
            FROM citations.publication_pipelines pp
            WHERE pp.doi = p.doi
        ) AS pipelines
    FROM citations.publications p
)
SELECT
    work_id,
    max(title) AS title,
    max(section) AS section,
    string_agg(DISTINCT pipelines, ', ') AS pipelines,
    max(journal) AS journal,
    max(publication_year) AS publication_year,
    max(publication_date) AS publication_date,
    max(cited_by_count) AS cited_by_count,
    string_agg(DISTINCT doi, ', ' ORDER BY doi) AS dois,
    'https://doi.org/' || min(doi) AS link
FROM listed
GROUP BY work_id
ORDER BY cited_by_count DESC NULLS LAST

-- "work_id","title","section","pipelines","journal","publication_year","publication_date","cited_by_count","dois","link"
