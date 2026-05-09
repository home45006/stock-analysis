# 代码规范

> 单人项目也要规范。三个月后回看自己的代码，能否一眼看懂决定项目能否继续。

---

## 工具链

| 工具 | 用途 | 配置文件 |
|---|---|---|
| **ruff** | Lint + 格式化（替代 flake8/isort）| `pyproject.toml` |
| **black** | 代码格式化 | `pyproject.toml` |
| **mypy** | 静态类型检查 | `pyproject.toml` |
| **loguru** | 日志（替代 print 与 logging）| 代码中初始化 |
| **pytest** | 测试 | `pyproject.toml` |
| **pre-commit** | 提交前自动跑 ruff + black + mypy | `.pre-commit-config.yaml` |

---

## Python 版本

最低 **Python 3.11**。优先使用现代语法：

```python
# ✅ 用 PEP 604 联合类型
def parse(x: str | int) -> dict[str, list[int]]: ...

# ❌ 不用 typing.Union / typing.Dict
from typing import Union, Dict, List
def parse(x: Union[str, int]) -> Dict[str, List[int]]: ...
```

---

## 命名约定

| 对象 | 风格 | 示例 |
|---|---|---|
| 模块 / 文件 | `snake_case` | `data_loader.py` |
| 类 | `PascalCase` | `BacktestEngine` |
| 函数 / 方法 / 变量 | `snake_case` | `get_kline_qfq` |
| 常量 | `UPPER_SNAKE_CASE` | `MAX_RETRY = 3` |
| 私有（模块内不导出）| 前缀 `_` | `_normalize_code` |
| 真正私有（强调不要碰）| 前缀 `__`（少用，触发名称改写）| `__internal_state` |
| 类型变量 | `T`, `K`, `V` 或 `TStrategy` | `TStrategy = TypeVar(...)` |

**业务命名**：股票代码字段统一 `code`；日期字段统一 `date`；不要混用 `symbol`/`ticker`/`stock_id`。

---

## 类型注解

**必须有 type hint 的场景**：

- 所有公开函数（模块外可调用）
- 类的 `__init__` 与公开方法
- 复杂返回类型（DataFrame、自定义类）

**可以省略 type hint 的场景**：

- 模块内部的辅助小函数（< 5 行）
- 一次性脚本

```python
# ✅
def get_kline(
    codes: list[str],
    start: date,
    end: date,
    adjust: Literal['qfq', 'hfq', 'none'] = 'qfq',
) -> pd.DataFrame:
    ...

# ❌
def get_kline(codes, start, end, adjust='qfq'):
    ...
```

**mypy 严格度**：项目级 `--strict` 对核心模块（`src/data`, `src/strategies`, `src/backtest`）开启；对 `notebooks/` 与 `tests/` 放宽。

---

## 文档字符串

公开函数与类必须有 docstring，使用 **Google 风格**：

```python
def run_backtest(config: BacktestConfig) -> BacktestResult:
    """执行一次完整回测。

    Args:
        config: 回测配置，包含策略、参数、时间窗口、成本等。

    Returns:
        BacktestResult，包含净值曲线、绩效指标、交易明细等。

    Raises:
        BacktestValidationError: 当配置未通过验证清单时。
        BacktestDataError: 当所需数据缺失时。

    Example:
        >>> result = run_backtest(BacktestConfig(
        ...     strategy_name="trend_ma",
        ...     start="2020-01-01",
        ...     end="2025-12-31",
        ... ))
        >>> result.metrics.sharpe
        1.23
    """
```

---

## 日志

**禁止用 `print()`**，统一用 loguru：

```python
from loguru import logger

logger.info("data update started", date=as_of, codes_count=len(codes))
logger.warning("akshare returned empty for {code}", code=code)
logger.error("validation failed", violations=violations)
```

日志规范：

- INFO：流程进度（开始/结束/关键节点）
- WARNING：可恢复的异常（重试、降级、默认值）
- ERROR：影响业务的失败
- DEBUG：开发调试用，生产环境关闭
- 结构化字段：用关键字参数传，不用 f-string 拼

---

## 异常处理

**禁止裸 `except:`**，必须捕获具体异常类型：

```python
# ✅
try:
    df = fetcher.fetch_kline(code)
except akshare.AKShareError as e:
    logger.warning("fetch failed for {code}: {err}", code=code, err=e)
    return pd.DataFrame()

# ❌
try:
    df = fetcher.fetch_kline(code)
except:
    pass
```

自定义异常基类放在 `src/exceptions.py`，按模块分子类。

---

## DataFrame 操作

- 优先**链式调用** + `assign`，避免反复中间变量
- 复杂转换拆函数，用 `pipe` 串联
- 大表处理用 `pd.merge` 而非 `for` 循环
- 时间索引明确用 `pd.DatetimeIndex`，时区用 `Asia/Shanghai`

```python
# ✅
result = (
    df
    .assign(ma5=lambda x: x['close'].rolling(5).mean())
    .assign(signal=lambda x: x['close'] > x['ma5'])
    .pipe(filter_tradable)
)

# ❌
df['ma5'] = df['close'].rolling(5).mean()
df['signal'] = df['close'] > df['ma5']
df = filter_tradable(df)
```

---

## 配置管理

**禁止硬编码参数**，所有可调项进 yaml + pydantic：

```python
# config/strategies/trend_ma.yaml
short_window: 5
long_window: 20
vol_filter: 1.5
```

```python
# src/strategies/trend_ma.py
class TrendMAParams(BaseModel):
    short_window: int = 5
    long_window: int = 20
    vol_filter: float = 1.5
```

---

## 注释

- **解释 why，不解释 what**。代码本身解释 what
- TODO 注释格式：`# TODO(yourname, 2026-05-09): ...`
- 复杂业务逻辑必须注释（如 A股特殊规则的处理）
- 删除"死代码"，不要靠注释保留

---

## 函数与类

- 函数 ≤ 50 行；超过则拆
- 函数参数 ≤ 5 个；超过则用 dataclass / pydantic 模型
- 类的方法 ≤ 15 个；超过则考虑拆类
- 单一职责：一个函数只做一件事

---

## 导入顺序

ruff 自动管理。手动写时遵循：

```python
# 1. 标准库
from datetime import date, datetime
from pathlib import Path

# 2. 第三方
import pandas as pd
import numpy as np
from pydantic import BaseModel

# 3. 本项目
from src.data import loader
from src.strategies.base import Strategy
```

---

## Git 提交前检查

提交前自动跑（pre-commit hook）：

```bash
ruff check . --fix
black .
mypy src/
pytest tests/unit -q
```

任一失败禁止提交。

---

## 代码审查（自审）

每次 commit 前问自己：

1. 三个月后看得懂吗？
2. 测试覆盖了吗？
3. 文档（特别是接口文档与字典）同步了吗？
4. 有没有引入未来函数？
5. 有没有硬编码路径或参数？

---

## pyproject.toml 关键配置示例

```toml
[tool.ruff]
line-length = 100
target-version = "py311"
select = ["E", "F", "I", "N", "W", "B", "UP", "SIM"]

[tool.black]
line-length = 100
target-version = ["py311"]

[tool.mypy]
python_version = "3.11"
strict = true
exclude = ["notebooks/", "tests/"]

[tool.pytest.ini_options]
addopts = "-ra --strict-markers"
testpaths = ["tests"]
```
