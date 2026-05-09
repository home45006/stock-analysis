# stock-analysis

> 面向波段/趋势交易者的 A股投资决策辅助系统。每日收盘后基于全市场数据产出可解释、可回测、可审计的投资参考信号。

⚠️ **声明**：本系统所有输出仅供参考，不构成投资建议。投资有风险，决策需独立。

---

## 核心功能

- **数据底座**：基于 AKShare 的全市场日线、财务、资金流、龙虎榜增量更新
- **特征因子**：技术、基本面、资金面、舆情四类因子的统一截面计算
- **策略库**：均线趋势、MACD 动量、超跌反弹、行业轮动等开箱即用策略
- **回测引擎**：包含 T+1、涨跌停、印花税、滑点的真实约束回测
- **决策融合**：多策略综合打分 + 风控过滤 + 每日关注列表
- **Dashboard**：Streamlit 实现的市场概览、选股结果、策略回测、自选监控
- **告警推送**：邮件 / 钉钉 Webhook 推送收盘后信号

---

## 技术栈

| 模块 | 选型 |
|---|---|
| 数据获取 | AKShare |
| 数据存储 | Parquet + DuckDB |
| 计算框架 | pandas + numpy + ta-lib |
| 回测框架 | vectorbt（主） + backtrader（备） |
| Web | Streamlit + Plotly |
| 调度 | APScheduler / cron |
| 包管理 | uv |

---

## 快速开始

```bash
# 1. 安装依赖
uv sync

# 2. 初始化数据（首次约 30 分钟）
uv run stock-cli init --since 2020-01-01

# 3. 每日增量更新（推荐 cron 17:00 触发）
uv run stock-cli update

# 4. 重算因子
uv run stock-cli factors recompute --date 2025-05-09

# 5. 生成今日 Top-20 关注列表
uv run stock-cli signal --date 2025-05-09

# 6. 跑一次回测
uv run stock-cli backtest -s trend_ma --start 2020-01-01 --end 2025-12-31

# 7. 启动 Dashboard
uv run streamlit run apps/dashboard.py

# 8. 一键流水线（数据→因子→信号→推送）
uv run python scripts/daily_pipeline.py
```

完整 CLI：

| 命令 | 用途 |
|---|---|
| `stock-cli init --since` | 全量初始化 |
| `stock-cli update` | 每日增量更新 |
| `stock-cli validate` | 校验 parquet 文件 |
| `stock-cli factors recompute --date` | 重算因子 |
| `stock-cli factors coverage --date` | 因子覆盖率 |
| `stock-cli signal --date` | 生成关注列表 |
| `stock-cli backtest -s X --start Y --end Z` | 跑回测 |

---

## 文档地图

完整文档体系参见 [`docs/DOCUMENTATION_PLAN.md`](docs/DOCUMENTATION_PLAN.md)。

| 类别 | 文档 |
|---|---|
| 项目总览 | [项目方案](PROJECT_PLAN.md) · [系统架构](docs/ARCHITECTURE.md) |
| 架构决策 | [ADR 索引](docs/01_architecture/adr/) |
| 接口契约 | [Loader API](docs/02_api/data-loader-api.md) · [Strategy API](docs/02_api/strategy-base-api.md) · [Backtest API](docs/02_api/backtest-api.md) · [Signal Schema](docs/02_api/signal-schema.md) |
| 数据规范 | [数据字典](docs/03_data/DATA_DICTIONARY.md) · [校验规则](docs/03_data/DATA_QUALITY_RULES.md) |
| A股领域 | [市场规则](docs/04_domain/MARKET_RULES.md) · [因子说明书](docs/04_domain/FACTOR_BOOK.md) · [策略说明书](docs/04_domain/STRATEGY_BOOK.md) |
| 开发规范 | [代码规范](docs/05_dev/CODING_STYLE.md) · [Git 工作流](docs/05_dev/GIT_WORKFLOW.md) · [项目结构](docs/05_dev/PROJECT_STRUCTURE.md) |
| 测试与回测 | [测试策略](docs/06_test/TEST_STRATEGY.md) · [回测验证清单](docs/06_test/BACKTEST_VALIDATION.md) |
| 配置与运维 | [配置项详表](docs/07_ops/CONFIG_REFERENCE.md) |
| 模板 | [回测报告模板](docs/09_process/BACKTEST_REPORT_TEMPLATE.md) · [投资复盘模板](docs/09_process/INVESTMENT_JOURNAL_TEMPLATE.md) |

---

## 项目目录结构

参见 [`docs/05_dev/PROJECT_STRUCTURE.md`](docs/05_dev/PROJECT_STRUCTURE.md)。

---

## 风险声明

本系统是个人决策辅助工具，不是投资顾问。所有信号、回测、报告均不构成投资建议。系统输出的任何信号都可能因数据错误、策略失效、市场环境变化而失效。**最终扣扳机的是你，不是系统**。

使用建议：先用模拟盘跟踪 1–3 个月，确认信号质量后再用最小仓位实盘验证，避免一开始就重仓。

---

## License

仅供个人学习与研究使用，禁止商用与对外提供投资建议服务。
