import os
import sys
from importlib.metadata import version

from cyclopts import App
from dotenv import load_dotenv

from . import citations_pipeline, github_pipeline, newsletter_pipeline, slack_pipeline, strict_syntax_pipeline

__version__ = version("nf_core_stats")


def _drop_unresolved_op_refs() -> list[str]:
    """Unset env vars that still hold 1Password `op://` references.

    `.env` may hold `op://` references (see `.env.example`). `op run --env-file .env` resolves
    them, but `load_dotenv()` alone would pass the literal reference to an API as a token and
    fail with a confusing 401. Dropping them gives the clear "token is not configured" error.
    """
    dropped = [key for key, value in os.environ.items() if value.startswith("op://")]
    for key in dropped:
        del os.environ[key]
    if dropped:
        print(
            f"nf_core_stats: ignoring unresolved 1Password references in {', '.join(sorted(dropped))}. "
            "Run through `op run --env-file .env -- ...` to resolve them.",
            file=sys.stderr,
        )
    return dropped


load_dotenv()
_drop_unresolved_op_refs()


app = App()
app.command(github_pipeline.main, "github")
app.command(slack_pipeline.main, "slack")
app.command(citations_pipeline.main, "citations")
app.command(newsletter_pipeline.main, "newsletter")
app.command(strict_syntax_pipeline.main, "strict-syntax")


if __name__ == "__main__":
    app()
