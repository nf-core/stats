USE nf_core_stats_bot;

-- Citations received per calendar year by the papers on nf-co.re/publications, per page
-- section. One count per OpenAlex work, so a preprint and its paper count once.
-- OpenAlex counts_by_year covers the last ten years; the current year is partial.
WITH works AS (
    SELECT DISTINCT
        p.openalex_id,
        p.section,
        y.year,
        y.cited_by_count
    FROM citations.publication_citations_by_year y
    JOIN citations.publications p USING (doi)
    WHERE p.openalex_id IS NOT NULL
)
SELECT
    year,
    section,
    sum(cited_by_count) AS citations
FROM works
GROUP BY year, section
ORDER BY year, section

-- "year","section","citations"
