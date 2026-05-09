# Signal Schema 信号数据契约

> 策略层与决策层之间的数据契约。所有策略产出的信号必须严格符合本规范。

---

## Signal

单条信号，对应"在某天对某只股票产生的某个动作建议"。

```python
@dataclass(frozen=True)
class Signal:
    code: str
    action: Literal['buy', 'sell', 'hold']
    score: float
    reason: dict[str, Any]
    generated_at: datetime
```

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| code | str | 6 位 A股代码（含交易所前缀可选） | `'600519'` 或 `'sh.600519'` |
| action | enum | `buy` / `sell` / `hold` | 建议动作 |
| score | float | `0.0 ≤ score ≤ 100.0` | 信号强度，越高越强；策略内部归一化 |
| reason | dict | JSON 可序列化 | 触发原因的结构化记录，必须包含触发该 action 用到的关键因子值 |
| generated_at | datetime | UTC+8 | 信号生成的物理时间 |

---

## SignalSet

某次策略运行的全部信号。

```python
@dataclass(frozen=True)
class SignalSet:
    strategy_name: str
    strategy_version: str
    as_of: date
    signals: list[Signal]
    params_hash: str
```

| 字段 | 类型 | 说明 |
|---|---|---|
| strategy_name | str | 与 `Strategy.name` 一致 |
| strategy_version | str | 与 `Strategy.version` 一致 |
| as_of | date | 信号针对哪个交易日 |
| signals | list[Signal] | 当次产出的全部信号 |
| params_hash | str | 策略参数的 SHA-256 前 12 位，用于追溯当时配置 |

---

## reason 字段约定

`reason` 是 dict，自由结构但必须满足：

1. **可 JSON 序列化**：所有值是 str / int / float / bool / list / dict
2. **可解释充分**：包含触发该信号的全部关键因子值，不依赖外部数据就能复述触发逻辑
3. **建议字段**：

```json
{
    "trigger": "ma_cross_up",
    "factors": {
        "tech_ma5": 12.34,
        "tech_ma20": 11.98,
        "tech_volume_ratio_5d": 1.78
    },
    "checks_passed": ["liquidity_ok", "not_st", "not_suspended"],
    "remarks": "首次金叉 + 量能放大 1.78 倍"
}
```

---

## 持久化 Schema（signals 表）

```sql
CREATE TABLE signals (
    generated_at        TIMESTAMP   NOT NULL,
    as_of               DATE        NOT NULL,
    strategy_name       VARCHAR     NOT NULL,
    strategy_version    VARCHAR     NOT NULL,
    params_hash         VARCHAR(12) NOT NULL,
    code                VARCHAR(10) NOT NULL,
    action              VARCHAR(8)  NOT NULL,  -- 'buy'/'sell'/'hold'
    score               DOUBLE      NOT NULL,
    reason              JSON        NOT NULL,
    PRIMARY KEY (as_of, strategy_name, params_hash, code)
);
```

主键设计保证了"同一策略同一参数同一日同一股票只有一条信号"，重跑幂等。

---

## 决策层聚合输出

L5 决策层在多策略 SignalSet 上聚合后，输出"今日关注列表"：

```python
@dataclass
class DailyWatchlist:
    as_of: date
    items: list[WatchlistItem]
    generated_at: datetime

@dataclass
class WatchlistItem:
    code: str
    final_score: float                  # 综合得分
    contributing_strategies: list[str]  # 哪些策略看好
    reasons: list[str]                  # 来自各策略的人话解释
    rank: int                           # 当日排名
    risk_flags: list[str]               # 风控标签（如 'high_volatility'）
```

---

## 版本演进

`Signal` / `SignalSet` 的字段属于核心契约，任何变更都会引发全项目改动：

- **新增可选字段**：minor 升级
- **新增必填字段**：major 升级
- **删除字段**：先 deprecated（一个 minor 版本后）再 removed
- **action 枚举扩展**（如新增 `'reduce'`）：minor，但 Screener 必须能容忍未知 action（默认忽略+告警）
