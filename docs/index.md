# A股投资分析系统 — 文档中心

> 面向波段/趋势交易者的 A股投资决策辅助系统。每日收盘后基于全市场数据产出可解释、可回测、可审计的投资参考信号。

⚠️ **声明**：本系统所有输出仅供参考，不构成投资建议。投资有风险，决策需独立。

---

## 快速导航

| 我想… | 去哪里 |
|---|---|
| 了解项目全貌 | [系统架构](ARCHITECTURE.md) · [开发计划](00_overview/DEVELOPMENT_PLAN.md) |
| 开始开发 | [快速开始](#快速开始) · [项目结构](05_dev/PROJECT_STRUCTURE.md) · [编码规范](05_dev/CODING_STYLE.md) |
| 查 API 接口 | [数据加载](02_api/data-loader-api.md) · [策略基类](02_api/strategy-base-api.md) · [回测引擎](02_api/backtest-api.md) · [信号 Schema](02_api/signal-schema.md) |
| 理解数据 | [数据字典](03_data/DATA_DICTIONARY.md) · [质量规则](03_data/DATA_QUALITY_RULES.md) · [Schema 定义](03_data/SCHEMAS/) |
| 学习 A股领域知识 | [市场规则](04_domain/MARKET_RULES.md) · [因子手册](04_domain/FACTOR_BOOK.md) · [策略手册](04_domain/STRATEGY_BOOK.md) |
| 了解架构决策 | [ADR 索引](01_architecture/adr/) |
| 测试与回测 | [测试策略](06_test/TEST_STRATEGY.md) · [回测验证](06_test/BACKTEST_VALIDATION.md) |
| 部署与运维 | [配置参考](07_ops/CONFIG_REFERENCE.md) |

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

---

## 技术栈

| 模块 | 选型 |
|---|---|
| 数据获取 | AKShare |
| 数据存储 | Parquet + DuckDB |
| 计算框架 | pandas + numpy + ta-lib |
| 回测框架 | vectorbt（主）+ backtrader（备） |
| Web | Streamlit + Plotly |
| 调度 | APScheduler / cron |
| 包管理 | uv |

---

## 系统架构概览

系统采用六层分层架构：

```
┌─────────────────────────────────┐
│   应用与交互层  Dashboard/CLI   │
├─────────────────────────────────┤
│   决策融合层  多策略打分+风控    │
├─────────────────────────────────┤
│   策略与回测层  策略库+回测引擎  │
├─────────────────────────────────┤
│   特征计算层  四类因子截面计算   │
├─────────────────────────────────┤
│   数据存储层  Parquet + DuckDB  │
├─────────────────────────────────┤
│   数据采集层  AKShare 增量抓取  │
└─────────────────────────────────┘
```

详细设计参见 → [系统架构设计文档](ARCHITECTURE.md)

---

## 核心流程

```
每日收盘 17:00
    ↓
数据增量更新 (stock-cli update)
    ↓
因子重算 (stock-cli factors recompute)
    ↓
策略信号生成 (stock-cli signal)
    ↓
多策略融合打分 + 风控过滤
    ↓
Top-N 关注列表 + 告警推送
    ↓
Dashboard 可视化查看
```

---

## 文档目录结构

```
docs/
├── index.md                  ← 你在这里
├── ARCHITECTURE.md           — 系统架构设计
├── DOCUMENTATION_PLAN.md     — 文档体系规划
├── 00_overview/              — 项目概览与规划
├── 01_architecture/adr/      — 架构决策记录
├── 02_api/                   — 接口契约文档
├── 03_data/                  — 数据字典与质量规则
├── 04_domain/                — A股领域知识
├── 05_dev/                   — 开发规范
├── 06_test/                  — 测试与回测验证
├── 07_ops/                   — 运维与配置
└── 09_process/               — 流程模板与报告
```

完整文档体系规划参见 → [DOCUMENTATION_PLAN.md](DOCUMENTATION_PLAN.md)

---

## CLI 命令速查

| 命令 | 用途 |
|---|---|
| `stock-cli init --since` | 全量初始化历史数据 |
| `stock-cli update` | 每日增量更新 |
| `stock-cli validate` | 校验 Parquet 文件完整性 |
| `stock-cli factors recompute --date` | 重算指定日期因子 |
| `stock-cli factors coverage --date` | 查看因子覆盖率 |
| `stock-cli signal --date` | 生成当日关注列表 |
| `stock-cli backtest -s X --start Y --end Z` | 运行策略回测 |

---

## 相关资源

- [项目 README](../README.md)
- [变更日志](../CHANGELOG.md)
- [项目方案](../PROJECT_PLAN.md)
