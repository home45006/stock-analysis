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
