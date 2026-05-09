# Backtest 引擎 API 接口契约

> 回测引擎的对外接口。封装 vectorbt，对策略代码屏蔽框架细节。所有回测必须通过本模块。

模块路径：`src/backtest/engine.py`

---

## 公开接口

### `run_backtest(config: BacktestConfig) -> BacktestResult`

执行一次完整回测。

```python
from src.backtest.engine import run_backtest, BacktestConfig

result = run_backtest(BacktestConfig(
    strategy_name="trend_ma",
    strategy_params={"short_window": 5, "long_window": 20},
    universe="csi300",
    start="2020-01-01",
    end="2025-12-31",
    capital=1_000_000,
    benchmark="000300.SH",
))
```

---

## BacktestConfig

```python
from pydantic import BaseModel, Field
from datetime import date
from typing import Literal

class BacktestConfig(BaseModel):
    # 策略
    strategy_name: str
    strategy_params: dict = Field(default_factory=dict)

    # 时间窗口
    start: date
    end: date

    # 股票池：预设池名（"all", "csi300", "csi500", "watchlist"）或自定义代码列表
    universe: str | list[str] = "all"

    # 资金与持仓
    capital: float = 1_000_000
    max_positions: int = 10            # 最大同时持仓数
    position_size: Literal['equal', 'score_weighted'] = 'equal'

    # 交易成本（默认贴近真实 A股）
    fee_rate: float = 0.00025          # 佣金费率（万 2.5）
    fee_min: float = 5.0                # 单笔最低佣金 5 元
    stamp_duty: float = 0.0005          # 印花税（卖出 0.05%）
    slippage: float = 0.001             # 滑点（买卖各 0.1%）

    # A股约束（默认全开，慎关）
    enforce_t_plus_1: bool = True
    enforce_price_limit: bool = True   # 涨跌停拒单
    enforce_suspension: bool = True    # 停牌跳过
    exclude_st: bool = True            # 剔除 ST
    exclude_new_listing_days: int = 60 # 剔除上市不足 N 天

    # 风控
    max_drawdown_stop: float | None = None  # 最大回撤熔断（如 0.20 表示 20%）
    stop_loss: float | None = None          # 单笔止损（如 0.10 表示 10%）
    take_profit: float | None = None

    # 基准
    benchmark: str = "000300.SH"

    # 输出
    save_trades: bool = True            # 是否保存逐笔交易
    save_positions: bool = True         # 是否保存每日持仓快照
```

---

## BacktestResult

```python
from dataclasses import dataclass
import pandas as pd

@dataclass
class BacktestResult:
    run_id: str                         # 唯一标识，用于持久化与追溯
    config: BacktestConfig
    metrics: "Metrics"                  # 见下
    equity_curve: pd.Series             # 净值曲线（index=date）
    benchmark_curve: pd.Series          # 基准净值曲线
    drawdown: pd.Series                 # 回撤序列
    trades: pd.DataFrame                # 逐笔交易
    positions: pd.DataFrame             # 每日持仓快照
    signals: pd.DataFrame               # 期间所有信号
    warnings: list[str]                 # 回测过程中的告警
```

---

## Metrics

```python
@dataclass
class Metrics:
    # 收益类
    total_return: float                 # 累计收益
    annual_return: float                # 年化收益
    excess_return: float                # 相对基准超额
    # 风险类
    max_drawdown: float                 # 最大回撤
    max_drawdown_duration: int          # 最长回撤天数
    volatility: float                   # 年化波动率
    # 风险调整收益
    sharpe: float                       # 夏普比（无风险利率默认 2%）
    sortino: float                      # 索提诺
    calmar: float                       # 卡玛比
    # 交易类
    win_rate: float                     # 胜率
    profit_loss_ratio: float            # 盈亏比
    avg_holding_days: float
    turnover: float                     # 换手率
    trade_count: int
    # 对比
    information_ratio: float            # 信息比率
    beta: float
    alpha: float
```

---

## 验证清单

每次调用 `run_backtest` 内部会自动检查 [`BACKTEST_VALIDATION.md`](../06_test/BACKTEST_VALIDATION.md) 的硬性项。任何项未达到时回测拒绝运行并抛 `BacktestValidationError`。

---

## 参数扫描接口

```python
from src.backtest.engine import run_grid

results = run_grid(
    base_config=base_cfg,
    grid={
        "strategy_params.short_window": [3, 5, 8],
        "strategy_params.long_window": [10, 20, 30, 60],
    },
    n_jobs=-1,                          # 并行度
)  # -> list[BacktestResult]
```

返回所有参数组合的回测结果，可进一步用 `analyze_grid(results)` 输出热力图与稳健性报告。

---

## 持久化

每次回测自动写入：

- `data/backtest/runs/{run_id}/config.json`
- `data/backtest/runs/{run_id}/metrics.json`
- `data/backtest/runs/{run_id}/equity.parquet`
- `data/backtest/runs/{run_id}/trades.parquet`
- `data/backtest/runs/{run_id}/positions.parquet`

通过 `load_run(run_id) -> BacktestResult` 恢复历史回测结果。

---

## 异常

```python
class BacktestError(Exception): pass
class BacktestValidationError(BacktestError): pass  # 验证清单未通过
class BacktestDataError(BacktestError): pass        # 数据缺失或不一致
class BacktestRuntimeError(BacktestError): pass     # 执行时错误
```

---

## 性能目标

| 场景 | 目标 |
|---|---|
| 单策略 + 沪深300 + 5 年 | < 10 s |
| 单策略 + 全市场 + 5 年 | < 60 s |
| 10×10 参数网格 + 沪深300 + 5 年 | < 5 min |

性能不达标时优先用 vectorbt 的并行特性优化，必要时拆分到 dask/joblib。
