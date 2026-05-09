# 测试策略

> 量化系统比一般业务系统更怕"沉默错误"——代码跑通但结果是错的。本文档定义"必测什么、怎么测、覆盖率底线"。

---

## 测试金字塔

```
                  ┌──────────────┐
                  │ 回归 (E2E)    │  ← 少量，金标准数据集
                  ├──────────────┤
                  │ 集成测试      │  ← 适量，端到端流水线
                  ├──────────────┤
                  │ 单元测试      │  ← 大量，模块内
                  └──────────────┘
```

---

## 1. 单元测试 `tests/unit/`

**覆盖目标**：每个模块的公开函数与类的核心路径。

**必测清单**：

| 模块 | 必测内容 |
|---|---|
| `data/fetcher.py` | mock akshare，验证限速、重试、错误转换 |
| `data/validator/` | 所有 HARD/SOFT 规则的正负样本 |
| `data/loader.py` | 各 get_* 方法的参数校验、空数据处理 |
| `indicators/technical.py` | 每个指标对照人工计算的金标准结果 |
| `fundamentals/*` | 每个打分函数对照已知样本 |
| `strategies/base.py` | 基类约束（参数校验、签名一致性）|
| `strategies/{name}.py` | 每个策略的入场/出场触发与不触发场景 |
| `backtest/engine.py` | T+1、涨跌停、印花税、滑点的执行正确性 |
| `backtest/metrics.py` | 每个指标对照已知样本 |
| `screener/*` | 多策略聚合的边界（无信号、单策略、冲突） |

**约定**：

- 测试文件 1:1 对应源文件：`src/X/Y.py` ↔ `tests/unit/X/test_Y.py`
- 每个公开函数至少 3 个测试：正常、边界、异常
- 使用 `pytest.fixture` 复用测试数据
- 使用 `pytest.mark.parametrize` 覆盖多组输入

**示例**：

```python
import pytest
import pandas as pd
from src.indicators.technical import rsi

class TestRSI:
    def test_basic_calculation(self, sample_kline):
        """对照人工计算的 RSI 值"""
        result = rsi(sample_kline['close'], window=14)
        expected = pd.Series([..., 67.32, 71.84, ...])
        pd.testing.assert_series_equal(result.tail(2), expected.tail(2), atol=0.01)

    @pytest.mark.parametrize("window", [6, 12, 14, 24])
    def test_window_variants(self, sample_kline, window):
        result = rsi(sample_kline['close'], window=window)
        assert result.between(0, 100).all()

    def test_all_same_price(self):
        """全部价格相同时 RSI 应为 50（约定值）"""
        s = pd.Series([10.0] * 30)
        assert rsi(s, 14).iloc[-1] == pytest.approx(50.0)

    def test_insufficient_data(self):
        """数据少于窗口时返回 NaN"""
        s = pd.Series([10.0, 11.0, 10.5])
        assert rsi(s, 14).isna().all()
```

---

## 2. 集成测试 `tests/integration/`

**覆盖目标**：跨模块流水线的端到端正确性。

**必测场景**：

| 场景 | 验证点 |
|---|---|
| 数据更新流水线 | mock akshare → fetcher → validator → loader 写入 → loader 读取一致 |
| 因子计算流水线 | 已知日线 → 因子表 → 因子值符合预期 |
| 单策略端到端 | loader → 策略 → SignalSet → 持久化 → 重读一致 |
| 回测端到端 | 策略 + 配置 → backtest → 结果包含所有必填字段，metrics 数值在合理区间 |
| 信号生成流水线 | 多策略 → 聚合 → 风控过滤 → watchlist 输出 |

**约定**：

- 使用专门的 `data/test_fixtures/` 微型数据集（5–10 只股票，1 年数据）
- 测试运行时不污染主存储（用 tmp_path）
- 慢测试用 `@pytest.mark.slow` 标记，CI 中可选跳过

---

## 3. 回归测试 `tests/regression/`

**覆盖目标**：守护"已知正确的结果"不被新代码破坏。

**金标准数据集**：

- 5 只代表性股票（如 600519 茅台、000001 平安、300750 宁德、688981 中芯、000300 沪深300）
- 时间窗口：2020-01-01 到 2024-12-31
- 数据已离线缓存到 `tests/fixtures/golden/`，不依赖网络

**必跑回归**：

| 项目 | 验证 |
|---|---|
| 因子值快照 | 每只股票每月底的因子值与历史快照一致 |
| 策略信号快照 | 每个策略在金标准窗口的信号列表与快照一致 |
| 回测结果快照 | 每个策略的关键指标（年化、夏普、最大回撤）与快照一致（容差 0.01%） |

**快照管理**：

- 首次跑测试生成快照到 `tests/regression/snapshots/`
- 任何故意的逻辑变更需要明确刷新快照（`pytest --snapshot-update`），且必须在 PR 描述说明原因
- 未明示的快照变化视为回归失败

---

## 4. 性能测试

**目标**：守护系统不在迭代中变慢。

**基准测试**（`tests/performance/`，用 pytest-benchmark）：

| 操作 | 基准目标 |
|---|---|
| `loader.get_kline(1只, 1年)` | < 100ms |
| `loader.get_factors(全市场, 1日)` | < 500ms |
| 因子重算（全市场, 1日） | < 5 min |
| 单策略 5 年沪深300 回测 | < 10s |

超过基准 50% 视为性能退化，需要排查或更新基准。

---

## 5. 数据质量测试

**目标**：守护数据底座的完整性。

**每日自动跑**（在数据更新后）：

| 检查 | 指标 |
|---|---|
| 全市场覆盖率 | 当日交易股票数应 > 4500（A股约 5000+ 只） |
| 因子覆盖率 | 每个因子的非空率应 > 90% |
| 最近 5 日数据连续性 | 无空缺日 |
| 财务数据更新及时性 | 报告期窗口内有新增数据 |

失败触发告警。

---

## 6. 覆盖率要求

| 模块 | 单元测试覆盖率底线 |
|---|---|
| `src/data/loader.py` | 90% |
| `src/data/validator/` | 90% |
| `src/indicators/`, `src/fundamentals/`, `src/sentiment/` | 85% |
| `src/strategies/` | 85%（每个策略含完整入场/出场场景）|
| `src/backtest/` | 90%（含 A股约束的所有分支）|
| `src/screener/`, `src/risk/` | 80% |
| `src/notify/`, `apps/` | 60%（UI 与外发更靠手测）|
| 项目整体 | ≥ 80% |

用 `pytest --cov=src --cov-report=html` 生成报告。

---

## 7. 测试运行约定

| 命令 | 用途 |
|---|---|
| `pytest tests/unit -q` | 快速反馈，开发时必跑 |
| `pytest tests/integration` | 提交前跑 |
| `pytest tests/regression` | 提交前必跑 |
| `pytest tests/performance --benchmark-only` | 周末批量跑 |
| `pytest -m "not slow"` | 排除慢测试 |

`pre-commit` 强制跑 `pytest tests/unit -q`。

---

## 8. 测试数据治理

**fixtures 目录结构**：

```
tests/fixtures/
├── golden/                     # 金标准（保持稳定）
│   ├── kline/
│   ├── factors/
│   └── snapshots/
├── samples/                    # 单元测试用小样本（手工构造）
└── mock/                       # mock akshare 响应
```

**金标准更新流程**：

1. 必要时（如发现历史数据有错）才更新
2. 更新通过 `scripts/refresh_golden.py` 重新拉取
3. 更新 PR 必须包含变更原因
4. 所有依赖金标准的快照同步刷新

---

## 9. CI 集成（可选）

单人项目可选在 GitHub Actions 配置：

```yaml
# .github/workflows/test.yml
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v2
      - run: uv sync
      - run: uv run pytest tests/unit tests/integration tests/regression --cov=src
      - run: uv run mypy src/
```

---

## 10. 测试反模式（避免）

- ❌ 单元测试依赖外部网络（mock 之）
- ❌ 测试间共享可变状态（用 fixture 隔离）
- ❌ 一个测试断言 10 件事（拆细）
- ❌ "时间旅行"测试（依赖 `datetime.now()`）→ 用 freezegun 固定
- ❌ 复制生产代码到测试里再断言"两边一致"（无效）
- ❌ 只测正例不测负例
