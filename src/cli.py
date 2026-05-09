"""统一 CLI 入口（typer）。

入口已注册为 ``stock-cli``（见 pyproject.toml ``[project.scripts]``）。
本模块只放骨架与 hello 子命令；具体业务子命令在 Phase 1+ 注册。

示例：

    $ stock-cli hello
    $ stock-cli config
    $ stock-cli version
"""

from __future__ import annotations

import json
import sys
from typing import Annotated

import typer

from src import __version__
from src.settings import get_settings

app = typer.Typer(
    name="stock-cli",
    help="A股个人量化投研系统 CLI",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def hello(
    name: Annotated[str, typer.Argument(help="问候对象")] = "stock-analysis",
) -> None:
    """打个招呼，确认 CLI 安装成功。"""
    typer.echo(f"hello, {name}!")


@app.command()
def version() -> None:
    """显示当前版本。"""
    typer.echo(__version__)


@app.command()
def config(
    show_secrets: Annotated[
        bool, typer.Option("--show-secrets", help="同时显示敏感配置（默认隐藏）")
    ] = False,
) -> None:
    """以 JSON 形式打印当前生效配置。"""
    settings = get_settings()
    data = settings.model_dump(mode="json")
    if not show_secrets:
        data.pop("secrets", None)
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def main() -> None:
    """脚本入口（兼容 ``python -m src.cli``）。"""
    try:
        app()
    except Exception as exc:  # noqa: BLE001 - top-level CLI guard
        typer.secho(f"error: {exc}", err=True, fg=typer.colors.RED)
        sys.exit(1)


if __name__ == "__main__":
    main()
