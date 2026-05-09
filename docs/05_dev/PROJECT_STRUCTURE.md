# 项目目录结构

> 每个文件该放哪、新模块怎么命名、什么不进仓库。规范越早定越省心。

---

## 完整目录

```
stock-analysis/
├── README.md
├── CHANGELOG.md
├── PROJECT_PLAN.md
├── pyproject.toml                  # uv / pip 依赖与工具配置
├── uv.lock                         # 锁定依赖版本
├── .python-version                 # 指定 Python 版本（3.11+）
├── .gitignore
├── .pre-commit-config.yaml
│
├── config/                         # 全部配置（yaml）
│   ├── settings.yaml               # 全局配置（路径、限速、时区）
│   ├── strategies/
│   │   ├── trend_ma.yaml
│   │   ├── macd_momentum.yaml
│   │   ├── oversold_rebound.yaml
│   │   ├── industry_rotation.yaml
│   │   └── weights.yaml            # 策略融合权重
│   ├── watchlist.yaml              # 自选股
│   └── secrets.example.yaml        # 凭证模板（实际 secrets.yaml 不入 git）
│
├── data/                           # 数据（不入 git）
│   ├── raw/                        # AKShare 原始抓取
│   ├── processed/                  # 清洗复权后的标准数据
│   ├── factors/                    # 因子计算结果
│   ├── signals/                    # 历史信号日志
│   ├── backtest/runs/              # 历次回测结果
│   ├── meta/                       # 元数据（last_update.json 等）
│   ├── audit/                      # 数据修订与变更审计
│   ├── quarantine/                 # 校验失败的数据
│   ├── cache/                      # 计算中间缓存（可清空）
│   └── factor_research/            # 因子有效性评估结果
│
├── src/                            # 全部业务代码
│   ├── __init__.py
│   ├── exceptions.py               # 自定义异常基类
│   ├── settings.py                 # pydantic-settings 全局配置加载
│   │
│   ├── data/                       # L1+L2 数据层
│   │   ├── __init__.py
│   │   ├── fetcher.py              # AKShare 抽象 + 限速重试
│   │   ├── updater.py              # 增量更新调度
│   │   ├── validator/              # 数据校验
│   │   │   ├── __init__.py
│   │   │   └── rules/              # 各表校验规则
│   │   ├── loader.py               # 统一查询接口
│   │   └── schemas.py              # pyarrow schema 定义
│   │
│   ├── indicators/                 # L3 技术指标
│   │   ├── __init__.py
│   │   ├── technical.py            # MA/MACD/RSI/BOLL 等
│   │   ├── risk.py                 # 波动率、流动性
│   │   └── meta.py                 # 行业、市值
│   │
│   ├── fundamentals/               # L3 基本面
│   │   ├── __init__.py
│   │   ├── valuation.py            # PE/PB/PEG
│   │   ├── profitability.py        # ROE/ROA/毛利率
│   │   ├── growth.py               # 增速
│   │   └── quality.py              # 现金流质量
│   │
│   ├── sentiment/                  # L3 资金/舆情
│   │   ├── __init__.py
│   │   ├── flow.py                 # 北向/主力净流入
│   │   ├── dragon.py               # 龙虎榜
│   │   └── news.py                 # 新闻情绪
│   │
│   ├── strategies/                 # L4 策略库
│   │   ├── __init__.py
│   │   ├── base.py                 # Strategy 基类
│   │   ├── trend_ma.py
│   │   ├── macd_momentum.py
│   │   ├── oversold_rebound.py
│   │   └── industry_rotation.py
│   │
│   ├── backtest/                   # L4 回测引擎
│   │   ├── __init__.py
│   │   ├── engine.py               # 主入口
│   │   ├── metrics.py              # 绩效计算
│   │   ├── constraints.py          # T+1/涨跌停/印花税
│   │   └── report.py               # 报告生成
│   │
│   ├── screener/                   # L5 选股与融合
│   │   ├── __init__.py
│   │   ├── aggregator.py           # 多策略信号聚合
│   │   └── ranker.py               # 综合打分排序
│   │
│   ├── risk/                       # L5 风控
│   │   ├── __init__.py
│   │   └── filters.py              # ST/停牌/流动性过滤
│   │
│   ├── notify/                     # L6 告警
│   │   ├── __init__.py
│   │   ├── email.py
│   │   └── dingtalk.py
│   │
│   └── cli.py                      # CLI 入口（typer）
│
├── apps/                           # 用户界面
│   ├── dashboard.py                # Streamlit 主入口
│   └── pages/                      # 多页面
│       ├── 01_market_overview.py
│       ├── 02_screener.py
│       ├── 03_watchlist.py
│       └── 04_backtest.py
│
├── notebooks/                      # 探索性分析
│   ├── 01_data_exploration.ipynb
│   ├── 02_factor_research.ipynb
│   └── ...
│
├── tests/
│   ├── unit/                       # 单元测试
│   │   ├── data/
│   │   ├── indicators/
│   │   ├── strategies/
│   │   └── backtest/
│   ├── integration/                # 集成测试
│   ├── regression/                 # 回归（金标准）
│   └── fixtures/                   # 测试数据
│
├── scripts/                        # 一次性脚本
│   ├── init_data.py                # 全量初始化数据
│   └── migrate_*.py                # 数据迁移
│
├── logs/                           # 运行日志（不入 git）
│
└── docs/                           # 文档（见 DOCUMENTATION_PLAN.md）
    ├── ARCHITECTURE.md
    ├── DOCUMENTATION_PLAN.md
    ├── 01_architecture/
    ├── 02_api/
    ├── 03_data/
    ├── 04_domain/
    ├── 05_dev/
    ├── 06_test/
    ├── 07_ops/
    ├── 08_user/
    └── 09_process/
```

---

## 放置规则

| 内容 | 放置位置 |
|---|---|
| 业务代码 | `src/` 对应模块 |
| Streamlit / FastAPI 入口 | `apps/` |
| 一次性脚本 | `scripts/` |
| Jupyter 探索 | `notebooks/` |
| 测试 | `tests/` 对应子目录 |
| 配置 yaml | `config/` |
| 数据 | `data/`（不入 git）|
| 日志 | `logs/`（不入 git）|
| 文档 | `docs/` 对应分类 |
| 临时文件 | 系统 tmp，禁止散落仓库 |

---

## 模块新增规范

新增模块时按以下顺序：

1. 在 `src/` 找最匹配的现有目录，能复用就不新建
2. 新建目录必须有 `__init__.py`，并在该模块的同级 `README.md` 或类 docstring 中说明职责
3. 模块必须有对应的 `tests/unit/{module}/` 测试目录
4. 公开接口在 `__init__.py` 显式 export，避免外部 `from src.data.loader.internal import _xxx`
5. 跨模块依赖只能"上层依赖下层"（参考 `ARCHITECTURE.md` 的分层）

---

## 文件命名

| 类型 | 规则 |
|---|---|
| Python 文件 | `snake_case.py` |
| 测试文件 | `test_{被测模块}.py` |
| 配置文件 | `snake_case.yaml`（小写）|
| 文档文件 | `UPPER_CASE.md`（顶层文档如 README/CHANGELOG）/ `lower_case.md`（子目录文档）|
| ADR | `{4位编号}-{kebab-case-标题}.md` |
| Notebook | `{2位编号}_{snake_case_主题}.ipynb` |

---

## 不进仓库的清单

参考 `.gitignore`，关键项：

- `data/` 全部
- `logs/` 全部
- `config/secrets.yaml` 与任何 `.env`
- 任何 `*.parquet` / `*.duckdb` / `*.db`
- IDE 配置（除非全员同款，否则 `.vscode/` 也不入）
- `.venv/`

---

## 路径访问

代码中**禁止硬编码绝对路径**。统一用 `src/settings.py` 里的 `paths`：

```python
# ✅
from src.settings import paths
df = pd.read_parquet(paths.processed / "kline_daily_qfq.parquet")

# ❌
df = pd.read_parquet("/Users/davidzhang/data/kline_daily_qfq.parquet")
```

`paths` 默认从工作目录解析，可被环境变量覆盖（便于跨机器迁移）。
