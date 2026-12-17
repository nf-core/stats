import os
import subprocess
import sys
from pathlib import Path

import pytest

COMMANDS = ["github", "slack", "citations", "newsletter", "strict-syntax"]
CLI = Path(sys.executable).parent / "nf_core_stats"


def _help(*args: str) -> subprocess.CompletedProcess:
    # No secrets in the environment: --help must not need them.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SOURCES__", "DESTINATION__"))}
    return subprocess.run([str(CLI), *args, "--help"], capture_output=True, text=True, env=env, check=False)


def test_help_works_without_secrets():
    result = _help()
    assert result.returncode == 0, result.stderr
    for command in COMMANDS:
        assert command in result.stdout


@pytest.mark.parametrize("command", COMMANDS)
def test_subcommand_help_works_without_secrets(command):
    result = _help(command)
    assert result.returncode == 0, result.stderr
