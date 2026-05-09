"""统一 CLI 入口（typer）。

入口已注册为 ``stock-cli``（见 pyproject.toml ``[project.scripts]``）。

子命令：
- ``stock-cli hello``：smoke test
- ``stock-cli version``：版本号
- ``stock-cli config``：打印当前配置
- ``stock-cli init --since YYYY-MM-DD``：全量初始化
- ``stock-cli update``：日常增量更新
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from typing import Annotated

import typer
from loguru import logger

from src import __version__
from src.settings import get_settings

app = typer.Typer(
    name="stock-cli",
    help="A股个人量化投研系统 CLI",
    no_args_is_help=True,
    add_completion=False,
)


# ---------------------------------------------------------------------------
# 通用
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# 数据子命令
# ---------------------------------------------------------------------------


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


@app.command("init")
def init_data(
    since: Annotated[str, typer.Option("--since", help="初始化起始日期 YYYY-MM-DD")],
    codes: Annotated[
        str | None,
        typer.Option("--codes", help="逗号分隔的股票代码；默认全市场（需先有 stock_basic）"),
    ] = None,
) -> None:
    """全量初始化数据：基础信息 + 日历 + 行情。"""
    from src.data.fetcher import default_fetcher
    from src.data.updater import Updater

    code_list = [c.strip() for c in codes.split(",")] if codes else None
    start_date = _parse_date(since)

    updater = Updater(default_fetcher())
    typer.echo(f"initializing data since {start_date}...")
    results = updater.initial_load(since=start_date, codes=code_list)
    typer.echo(json.dumps(results, indent=2, ensure_ascii=False))


@app.command("update")
def update_data(
    codes: Annotated[
        str | None,
        typer.Option("--codes", help="逗号分隔的股票代码；默认全市场"),
    ] = None,
) -> None:
    """每日增量更新。"""
    from src.data.fetcher import default_fetcher
    from src.data.updater import Updater

    code_list = [c.strip() for c in codes.split(",")] if codes else None
    updater = Updater(default_fetcher())
    typer.echo("running daily increment...")
    results = updater.daily_increment(code_list)
    typer.echo(json.dumps(results, indent=2, ensure_ascii=False))


@app.command("validate")
def validate_table(
    table: Annotated[str, typer.Argument(help="schema 名，如 kline_daily_qfq")],
    file: Annotated[str, typer.Argument(help="待校验 parquet 文件")],
) -> None:
    """跑一个 parquet 文件的全部校验规则。"""
    import pandas as pd

    from src.data.validator import validate

    df = pd.read_parquet(file)
    result = validate(df, schema_name=table)
    typer.echo(result.summary())
    for v in result.violations:
        typer.echo(f"  {v}")
    if result.hard:
        sys.exit(1)


# ---------------------------------------------------------------------------
# 因子子命令
# ---------------------------------------------------------------------------


factors_app = typer.Typer(help="因子计算与覆盖率报告")
app.add_typer(factors_app, name="factors")


@factors_app.command("recompute")
def factors_recompute(
    as_of: Annotated[str, typer.Option("--date", help="截面日期 YYYY-MM-DD")],
    codes: Annotated[
        str | None,
        typer.Option("--codes", help="逗号分隔股票代码；默认全市场"),
    ] = None,
    lookback_days: Annotated[
        int,
        typer.Option("--lookback", help="回溯天数（用于 rolling 因子）"),
    ] = 250,
) -> None:
    """重算指定日期的截面因子并写入 factors_daily。"""

    from datetime import timedelta

    from src.data.loader import Loader
    from src.data.schemas import factors_daily_schema
    from src.data.storage import write_partitioned
    from src.factors import DEFAULT_FACTORS, compute_factors
    from src.settings import get_settings

    target = _parse_date(as_of)
    start = target - timedelta(days=lookback_days)

    loader = Loader()
    code_list = (
        [c.strip() for c in codes.split(",")] if codes else loader.get_universe(target)
    )
    if not code_list:
        typer.echo("no codes to compute; populate stock_basic first", err=True)
        raise typer.Exit(2)

    typer.echo(f"loading kline for {len(code_list)} codes ...")
    panel = loader.get_kline(code_list, start, target)
    if panel.empty:
        typer.echo("no kline data in window", err=True)
        raise typer.Exit(2)

    typer.echo("computing factors ...")
    factors = compute_factors(panel, as_of=target)
    if factors.empty:
        typer.echo("factor result is empty", err=True)
        raise typer.Exit(2)

    schema = factors_daily_schema([f.name for f in DEFAULT_FACTORS])
    root = get_settings().data.processed / "factors_daily"
    n = write_partitioned(factors, schema, root)
    typer.echo(f"wrote {n} factor rows -> {root}")


@app.command("signal")
def signal_cmd(
    as_of: Annotated[str, typer.Option("--date", help="截面日期 YYYY-MM-DD")],
    strategies: Annotated[
        str,
        typer.Option(
            "--strategies",
            help="逗号分隔策略名；默认 trend_ma,macd_momentum,oversold_rebound,industry_rotation",
        ),
    ] = "trend_ma,macd_momentum,oversold_rebound,industry_rotation",
    top_n: Annotated[int, typer.Option("--top", help="入选数量")] = 20,
) -> None:
    """生成当日关注列表并落盘到 signals/ 分区表。"""
    import pandas as pd

    from src.data.loader import Loader
    from src.screener.watchlist import build_watchlist, persist_signals
    from src.strategies import get_strategy

    target = _parse_date(as_of)
    loader = Loader()

    strategy_names = [n.strip() for n in strategies.split(",") if n.strip()]
    instances = {n: get_strategy(n)(loader=loader) for n in strategy_names}

    sets = [s.generate_signals(target) for s in instances.values()]
    basic_path = loader.paths.processed / "stock_basic.parquet"
    basic = pd.read_parquet(basic_path) if basic_path.exists() else pd.DataFrame()

    watchlist = build_watchlist(
        signal_sets=sets,
        as_of=target,
        basic=basic,
        explainers=instances,
        top_n=top_n,
    )
    n_persisted = persist_signals(watchlist)
    typer.echo(f"top {len(watchlist.items)} watchlist for {target}")
    for i, item in enumerate(watchlist.items, start=1):
        typer.echo(
            f"  {i:2d}. {item.code} score={item.score:5.1f} | {watchlist.explanations.get(item.code, '')}"
        )
    typer.echo(f"persisted {n_persisted} rows")


@app.command("backtest")
def backtest_cmd(
    strategy: Annotated[str, typer.Option("--strategy", "-s", help="策略名")],
    start: Annotated[str, typer.Option("--start", help="起始日期 YYYY-MM-DD")],
    end: Annotated[str, typer.Option("--end", help="结束日期 YYYY-MM-DD")],
    universe: Annotated[str, typer.Option("--universe", help="股票池：all / 逗号分隔代码")] = "all",
    capital: Annotated[float, typer.Option("--capital", help="初始资金")] = 1_000_000,
    params_json: Annotated[
        str | None,
        typer.Option("--params", help="策略参数 JSON，如 '{\"short_window\":5}'"),
    ] = None,
) -> None:
    """跑一次回测，结果写到 data/backtest/runs/{run_id}/。"""
    from src.backtest import BacktestConfig, run_backtest, save_run, write_report

    params = json.loads(params_json) if params_json else {}
    universe_arg: str | list[str] = (
        [c.strip() for c in universe.split(",")] if "," in universe else universe
    )
    cfg = BacktestConfig(
        strategy_name=strategy,
        strategy_params=params,
        start=_parse_date(start),
        end=_parse_date(end),
        universe=universe_arg,
        capital=capital,
    )
    typer.echo(f"running backtest: {cfg.strategy_name} {cfg.start}..{cfg.end}")
    result = run_backtest(cfg)
    base = save_run(result)
    write_report(result, base / "REPORT.md")
    typer.echo(json.dumps(result.metrics.to_dict(), indent=2, ensure_ascii=False))
    typer.echo(f"saved to {base}")


@factors_app.command("coverage")
def factors_coverage_cmd(
    as_of: Annotated[str, typer.Option("--date", help="YYYY-MM-DD")],
) -> None:
    """打印当日各因子的覆盖率。"""
    import pandas as pd

    from src.factors import factor_coverage
    from src.settings import get_settings

    target = _parse_date(as_of)
    path = get_settings().data.processed / "factors_daily" / f"date={target}" / "data.parquet"
    if not path.exists():
        typer.echo(f"no factors at {path}", err=True)
        raise typer.Exit(2)
    df = pd.read_parquet(path)
    cov = factor_coverage(df)
    typer.echo(cov.to_string(index=False))


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def main() -> None:
    """脚本入口（兼容 ``python -m src.cli``）。"""
    try:
        app()
    except Exception as exc:  # noqa: BLE001 - top-level CLI guard
        logger.exception("CLI failed")
        typer.secho(f"error: {exc}", err=True, fg=typer.colors.RED)
        sys.exit(1)


if __name__ == "__main__":
    main()
