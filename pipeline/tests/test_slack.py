import pytest
from dlt.extract.exceptions import ResourceExtractionError
from slack_sdk.errors import SlackApiError

from nf_core_stats import slack_pipeline


@pytest.mark.parametrize("sdk_error", [True, False])
def test_failed_slack_page_cannot_produce_partial_workspace_stats(sdk_error):
    class Slack:
        def users_list(self, *, cursor, limit):
            if not cursor:
                return {"ok": True, "members": [{"id": "A", "name": "a"}], "response_metadata": {"next_cursor": "2"}}
            if sdk_error:
                raise SlackApiError("rate limited", response={"ok": False})
            return {"ok": False, "error": "ratelimited"}

    with pytest.raises(ResourceExtractionError) as error:
        list(slack_pipeline.slack_stats_resource(Slack()))
    assert isinstance(error.value.__cause__, SlackApiError if sdk_error else ValueError)
