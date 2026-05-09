# Changelog

本文件记录项目的所有显著变更。格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [SemVer](https://semver.org/lang/zh-CN/)。

类型说明：
- **Added**：新增功能
- **Changed**：现有功能变更
- **Deprecated**：即将移除的功能
- **Removed**：已移除的功能
- **Fixed**：缺陷修复
- **Security**：安全相关修复

---

## [Unreleased]

### Added
- **Phase 1 数据底座（部分）**：
  - `src/data/schemas.py`：pyarrow schema 定义（kline/financial/stock_basic/calendar/north_money/dragon_tiger/signals/factors_daily）
  - `src/data/fetcher.py`：抽象 `Fetcher` 基类 + `AKShareFetcher`、令牌桶限速器、指数退避重试
  - `src/data/validator/`：HARD/SOFT/INFO 三档校验框架，已实现 K1-K10、F1-F5、B1-B3 规则
  - `src/data/storage.py`：原子写 parquet（tmp+replace）、按 schema 强校验、按 PK 去重 upsert、按分区写
  - `src/data/loader.py`：DuckDB-backed `Loader`，提供 `get_kline / get_universe / get_calendar / get_factors / get_financial / query`
  - `src/data/updater.py`：增量更新调度，含元数据维护与隔离区（quarantine）
  - `stock-cli init / update / validate` 三个数据子命令
  - 42 个新增数据层单元测试（fetcher/validator/storage/loader/updater）
- **Phase 0 项目骨架**：
  - `pyproject.toml` 配置 uv 依赖、ruff/black/mypy/pytest 工具链
  - 标准目录结构（`src/`、`tests/`、`config/`、`data/`、`apps/` 等）
  - `src/exceptions.py`：项目异常层次（数据 / 因子 / 策略 / 回测 / 信号 / 通知）
  - `src/settings.py`：pydantic-settings 全局配置加载（env > yaml > 默认值）
  - `src/cli.py`：typer CLI 骨架，含 `hello` / `version` / `config` 命令
  - `config/settings.yaml` + `config/secrets.example.yaml` 配置模板
  - smoke / settings / exceptions / cli 单元测试（20 用例全过）
  - `.pre-commit-config.yaml`、`.gitignore`
- 项目方案文档 `PROJECT_PLAN.md`
- 系统架构设计文档 `docs/ARCHITECTURE.md`
- 文档体系规划 `docs/DOCUMENTATION_PLAN.md`
- P0 级配套文档全套：5 份 ADR、4 份 API 契约、数据/领域/开发规范/测试/运维/模板共 ~20 份
- README 与 CHANGELOG 骨架

### Changed
- 无

### Fixed
- 无

---

## 版本规划（节选）

- **v0.1.0**（计划）：数据底座 + AKShare 抓取 + DuckDB 存储 + 基本 CLI
- **v0.2.0**（计划）：技术指标 + 基本面打分 + 因子宽表
- **v0.3.0**（计划）：4 个原型策略 + vectorbt 回测引擎
- **v0.4.0**（计划）：决策融合层 + 风控过滤 + 信号输出
- **v0.5.0**（计划）：Streamlit Dashboard + 告警推送
- **v1.0.0**（计划）：纸面跟单 1–3 个月验证后正式发布

详见 [`docs/00_overview/ROADMAP.md`](docs/00_overview/ROADMAP.md)（待补，P1 级）。
