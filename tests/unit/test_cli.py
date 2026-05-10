"""单元测试：CLI 骨架命令。"""

from __future__ import annotations

import json

from typer.testing import CliRunner

from src import __version__
from src.cli import app

runner = CliRunner()


def test_hello_default() -> None:
    result = runner.invoke(app, ["hello"])
    assert result.exit_code == 0
    assert "stock-analysis" in result.stdout


def test_hello_with_name() -> None:
    result = runner.invoke(app, ["hello", "david"])
    assert result.exit_code == 0
    assert "david" in result.stdout


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_config_command_outputs_json(tmp_config_dir) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["config"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert "fetcher" in payload
    assert "rate_limit_per_sec" in payload["fetcher"]


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    # typer.no_args_is_help -> exit 0 or 2 depending on version
    assert result.exit_code in (0, 2)
    assert "stock-cli" in result.stdout.lower() or "Usage" in result.stdout
