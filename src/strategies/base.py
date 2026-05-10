"""策略抽象基类（按 ``docs/02_api/strategy-base-api.md``）。"""

from __future__ import annotations

import abc
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel

# ---------------------------------------------------------------------------
# 信号 dataclass
# ---------------------------------------------------------------------------


Action = Literal["buy", "sell", "hold"]


@dataclass(frozen=True)
class Signal:
    """单只股票的信号。"""

    code: str
    action: Action
    score: float  # 0-100，越高越强
    reason: dict[str, Any]
    generated_at: datetime = field(default_factory=datetime.now)


@dataclass(frozen=True)
class SignalSet:
    """某策略某日的信号集合。"""

    strategy_name: str
    strategy_version: str
    as_of: date
    signals: list[Signal]
    params_hash: str

    def __len__(self) -> int:
        return len(self.signals)

    def filter(self, action: Action) -> list[Signal]:
        return [s for s in self.signals if s.action == action]


# ---------------------------------------------------------------------------
# Strategy 基类
# ---------------------------------------------------------------------------


class Strategy(abc.ABC):
    """策略抽象基类。"""

    name: str = ""
    version: str = "0.1.0"
    description: str = ""

    def __init__(
        self,
        params: dict[str, Any] | None = None,
        *,
        loader: Any | None = None,
    ) -> None:
        if not self.name:
            raise ValueError(f"{type(self).__name__} 必须设置 name 字段")
        schema = self.config_schema()
        # ``params`` is intentionally typed as ``Any`` to simplify subclass access.
        # mypy 严格模式下，子类访问参数字段会丢失类型信息，但策略实现里我们
        # 用 pydantic 校验保证字段存在。
        self.params: Any = schema(**(params or {}))
        self._loader = loader

    @property
    def loader(self) -> Any:
        """获取数据加载器；未注入时延迟实例化默认 Loader。"""
        if self._loader is None:
            from src.data.loader import Loader

            self._loader = Loader()
        return self._loader

    # ---------------------------------------------------------------
    # 抽象方法
    # ---------------------------------------------------------------

    @classmethod
    @abc.abstractmethod
    def config_schema(cls) -> type[BaseModel]:
        """返回参数 schema 类。"""

    @abc.abstractmethod
    def generate_signals(self, as_of: date) -> SignalSet:
        """生成 as_of 日的信号集合。"""

    @abc.abstractmethod
    def describe(self, signal: Signal) -> str:
        """中文解释信号触发原因。"""

    # ---------------------------------------------------------------
    # 工具
    # ---------------------------------------------------------------

    def params_hash(self) -> str:
        """参数指纹（用于追溯）。"""
        payload = json.dumps(
            {
                "name": self.name,
                "version": self.version,
                "params": self.params.model_dump(),
            },
            sort_keys=True,
        )
        return hashlib.sha1(payload.encode()).hexdigest()[:12]


__all__ = ["Action", "Signal", "SignalSet", "Strategy"]
