import re
from pathlib import Path

import pytest

from nf_core_stats import strict_syntax_pipeline as ssp

SOURCES = Path(__file__).resolve().parents[2] / "sources" / "nfcore_db"


@pytest.mark.parametrize(
    ("resource", "table"),
    [
        (ssp.strict_syntax_pipelines_resource, "strict_syntax_pipelines"),
        (ssp.strict_syntax_modules_resource, "strict_syntax_modules"),
        (ssp.strict_syntax_subworkflows_resource, "strict_syntax_subworkflows"),
        (ssp.strict_syntax_history_resource, "strict_syntax_history"),
    ],
)
def test_resource_writes_the_table_the_dashboard_reads(resource, table):
    # dlt names a table after its resource, which defaults to the function name
    # (`..._resource`). The Evidence sources read `strict_syntax.<table>`, so the
    # names have to match or the page silently shows nothing.
    assert resource.name == table
    sql = (SOURCES / f"{table}.sql").read_text()
    assert re.search(rf"\bstrict_syntax\.{table}\b", sql)
