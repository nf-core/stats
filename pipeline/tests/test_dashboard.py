"""Exercise dashboard SQL against known counts, without a MotherDuck connection."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def db():
    with duckdb.connect() as conn:
        conn.execute("""
            ATTACH ':memory:' AS nf_core_stats_bot;
            USE nf_core_stats_bot;
            CREATE SCHEMA github;
            CREATE SCHEMA nfcore_db;
            CREATE TABLE github.nfcore_pipelines AS
            SELECT * FROM (VALUES
                ('tools', 'core', false, DATE '2023-12-01', NULL, NULL),
                ('retired', 'pipeline', true, DATE '2024-01-01', NULL, DATE '2024-01-02'),
                ('rna', 'pipeline', false, DATE '2024-01-02', DATE '2024-02-01', DATE '2024-06-01'),
                ('dna', 'pipeline', false, DATE '2024-01-02', NULL, NULL)
            ) AS p(name, category, archived, gh_created_at, first_release_date, last_release_date);
            CREATE TABLE github.issue_stats AS
            SELECT * FROM (VALUES
                ('tools', 'issue', DATE '2024-01-01', DATE '2024-01-01', 0),
                ('rna', 'issue', DATE '2024-01-02', DATE '2024-02-01', 2592000),
                ('rna', 'issue', DATE '2024-01-02', NULL, NULL),
                ('rna', 'pr', DATE '2024-01-02', NULL, NULL),
                ('tools', 'pr', DATE '2024-02-01', NULL, NULL)
            ) AS i(pipeline_name, issue_type, created_at, closed_at, closed_wait_seconds)
        """)
        yield conn


def materialize(db, name):
    sql = (ROOT / "sources/nfcore_db" / f"{name}.sql").read_text()
    db.execute(f"CREATE TABLE nfcore_db.{name} AS " + sql.removeprefix("USE nf_core_stats_bot;"))


def query(db, name):
    return db.execute((ROOT / "queries" / f"{name}.sql").read_text()).fetchall()


def test_open_counts_include_closures_in_weeks_without_new_issues(db):
    materialize(db, "issue_backlog")
    rows = query(db, "code/growth_issues_and_prs")
    assert rows[0][1:] == (1, 2)
    assert rows[-1][1:] == (2, 1)
    assert (date(2024, 1, 29), 1, 2) in rows


def test_creation_week_counts_use_current_status_without_smoothing(db):
    materialize(db, "issues_and_prs_over_time")
    assert db.execute("""
        SELECT type, closed_merged, open FROM nfcore_db.issues_and_prs_over_time
        ORDER BY type, timestamp
    """).fetchall() == [("issue", 2, 1), ("pr", 0, 1), ("pr", 0, 1)]


def test_close_times_use_repo_category_and_include_immediate_closures(db):
    materialize(db, "response_times")
    rows = db.execute("""
        SELECT label, pipeline_time_to_close, core_time_to_close FROM nfcore_db.response_times
        WHERE type = 'issue' AND label IN ('1 hour', '1 month') ORDER BY min_seconds
    """).fetchall()
    assert rows == [("1 hour", 0, 1), ("1 month", 1, 0)]
    assert db.execute("""
        SELECT count(*), count(pipeline_time_to_close), count(core_time_to_close)
        FROM nfcore_db.response_times WHERE type = 'pr'
    """).fetchone() == (19, 0, 0)


def test_pipeline_cards_exclude_core_and_archived_and_use_first_release(db):
    materialize(db, "pipeline_numbers")
    rows = query(db, "code/growth_gh_repos")
    assert rows[0][1:] == (2, 1)
    assert rows[-1][1:] == (2, 0)
    # The Feb 1 release falls in the week beginning Monday Jan 29.
    assert min(week for week, _, released in rows if released).date() == date(2024, 1, 29)


def test_monthly_slack_count_uses_latest_not_peak_or_distinct_values(db):
    db.execute("""
        CREATE TABLE nfcore_db.slack_users AS SELECT * FROM (VALUES
            (DATE '2026-01-01', 12, 'active_users'),
            (DATE '2026-01-02', 8, 'active_users'),
            (DATE '2026-01-02', 5, 'inactive_users')
        ) AS s(timestamp, value, category);
    """)
    assert [row[1] for row in query(db, "community/growth_slack_users")] == [8]


def test_author_is_not_split_when_avatar_changes_across_repositories(db):
    db.execute("""
        CREATE TABLE github.contributor_stats AS SELECT * FROM (VALUES
            ('rna', 'alice', 'old', DATE '2024-03-01', 2, 10, 5),
            ('tools', 'alice', 'new', DATE '2024-04-01', 3, 15, 0),
            ('dna', 'bob', 'other', DATE '2024-04-01', 0, 0, 0)
        ) AS c(pipeline_name, author, avatar_url, week_date, week_commits, week_additions, week_deletions)
    """)
    materialize(db, "gh_contributors")
    rows = query(db, "code/contributors_leaderboard")
    assert len(rows) == 1
    assert rows[0][1:5] == (5, 2, 3, 60)
    assert 'src="new"' in rows[0][0]
