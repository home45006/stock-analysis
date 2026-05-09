# Strategy 基类 API 接口契约

> 所有策略实现的统一抽象。新增策略只需继承基类、实现三个方法，即可被 Screener 自动发现与调度。

模块路径：`src/strategies/base.py`

---

## 基类定义

```python
from abc import ABC, abstractmethod
from datetime import date
from typing import Any
from pydantic import BaseModel

class Strategy(ABC):
    """策略抽象基类"""

    # 子类必须覆写
    name: str = ""           # 策略唯一标识（snake_case）
    version: str = "0.1.0"   # 策略版本（参数变化时升 patch，逻辑变化升 minor）
    description: str = ""    # 一句话描述

    def __init__(self, params: dict[str, Any] | None = None):
        self.params = self.config_schema()(**(params or {}))

    @classmethod
    @abstractmethod
    def config_schema(cls) -> type[BaseModel]:
        """返回策略参数的 pydantic schema 类"""
        ...

    @abstractmethod
    def generate_signals(self, as_of: date) -> "SignalSet":
        """生成 as_of 日的信号集合"""
        ...

    @abstractmethod
    def describe(self, signal: "Signal") -> str:
        """用一句中文解释 signal 为什么触发"""
        ...
```

---

## 子类约束

### 1. 命名

- `name` 全局唯一，snake_case，长度 ≤ 30
- 文件名与 `name` 一致：`src/strategies/{name}.py`
- 类名 PascalCase，如 `TrendMA`, `MACDMomentum`

### 2. 配置

参数必须用 pydantic 模型定义，提供默认值与字段说明：

```python
from pydantic import BaseModel, Field

class TrendMAParams(BaseModel):
    short_window: int = Field(5, ge=2, le=60, description="短均线窗口")
    long_window: int = Field(20, ge=5, le=250, description="长均线窗口")
    vol_filter: float = Field(1.5, ge=1.0, description="量能放大倍数阈值")
```

### 3. 数据访问

策略代码**只能**通过 `loader` 访问数据，禁止直接读 Parquet、禁止直接 import akshare。

### 4. 无未来函数

`generate_signals(as_of)` 中所有计算只能用 `as_of` 及之前的数据。如果使用滚动窗口，确保窗口完全在 `as_of` 之前。

---

## SignalSet 与 Signal

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

@dataclass(frozen=True)
class Signal:
    code: str                            # 股票代码 6 位
    action: Literal['buy', 'sell', 'hold']
    score: float                         # 0–100，越高越强
    reason: dict[str, Any]               # 触发原因结构化记录
    generated_at: datetime               # 信号生成时间

@dataclass(frozen=True)
class SignalSet:
    strategy_name: str
    strategy_version: str
    as_of: date
    signals: list[Signal]
    params_hash: str                     # 参数指纹，用于追溯
```

详细字段定义见 [`signal-schema.md`](signal-schema.md)。

---

## 完整示例

```python
# src/strategies/trend_ma.py
from datetime import date
from pydantic import BaseModel, Field
from src.strategies.base import Strategy, Signal, SignalSet
from src.data import loader

class TrendMAParams(BaseModel):
    short_window: int = Field(5, ge=2, le=60)
    long_window: int = Field(20, ge=5, le=250)

class TrendMA(Strategy):
    name = "trend_ma"
    version = "0.1.0"
    description = "短均线上穿长均线 + 量能放大"

    @classmethod
    def config_schema(cls):
        return TrendMAParams

    def generate_signals(self, as_of: date) -> SignalSet:
        factors = loader.get_factors(
            date=as_of,
            factor_names=[
                f"tech_ma{self.params.short_window}",
                f"tech_ma{self.params.long_window}",
                "tech_volume_ratio_5d",
            ],
        )
        # 选股逻辑：短均线 > 长均线 且 量比 > 1.5
        # ...省略...
        return SignalSet(
            strategy_name=self.name,
            strategy_version=self.version,
            as_of=as_of,
            signals=signals,
            params_hash=self._params_hash(),
        )

    def describe(self, signal: Signal) -> str:
        r = signal.reason
        return (
            f"{signal.code}: MA{self.params.short_window}={r['ma_short']:.2f} "
            f"上穿 MA{self.params.long_window}={r['ma_long']:.2f}，"
            f"5日量比 {r['vol_ratio']:.2f}"
        )
```

---

## 策略注册与发现

策略通过文件存在自动发现，不需要手动注册：

```python
# src/strategies/__init__.py
from src.strategies.base import Strategy
import importlib
import pkgutil

def discover_strategies() -> dict[str, type[Strategy]]:
    """扫描 strategies 包，发现所有 Strategy 子类"""
    # ...实现略...
```

---

## 测试要求

每个策略至少包含三类测试：

1. **逻辑测试**：构造已知输入，验证信号生成正确
2. **无未来函数测试**：用 `as_of` 之前的数据计算的因子，与 `as_of` 当日因子值完全一致
3. **回归测试**：固定输入下，输出与历史快照一致

---

## 版本兼容

`Strategy` 基类签名变化需要全项目同步升级（major 版本）。新增可选方法（带默认实现）属于 minor。子类自身的 `version` 字段独立管理。
