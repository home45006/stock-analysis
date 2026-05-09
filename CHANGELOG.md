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

### Implementation summary

按 `docs/00_overview/DEVELOPMENT_PLAN.md` 完成 Phase 0-5 端到端骨架。

- **代码量**：~7100 行（src 5400 + tests 1700）
- **测试**：153 用例，全部通过（≈ 2.2s）
- **工具链**：`uv run pytest` / `ruff check` / `mypy src` 全绿
- **CLI**：9 个子命令注册成功
- **架构**：完全遵循 `docs/ARCHITECTURE.md` 的 L1-L6 分层

### Added
- **Phase 5 Dashboard 增强（可视化全套）**：
  - `apps/_charts.py`：Plotly 通用图表组件库
    - K 线 + 成交量副图（A股红涨绿跌）
    - 净值曲线（含基准）+ 回撤区域图
    - 月度收益热力图（年×月）
    - 行业涨跌横向 bar / 行业分布饼图
    - 因子雷达 / 直方图 / 多曲线叠加
    - 通用时序折线
  - `apps/_data_access.py`：数据访问层
    - 真实数据缓存（@st.cache_data）
    - 7 个 demo 数据工厂（kline/signals/index/industry/north/factor/IC/quintile）
    - `is_demo_mode()` + `demo_banner()`：无数据时自动降级到合成数据
  - 6 个 Streamlit 页面（全部 HTTP 200 验证通过）：
    - `dashboard.py`：欢迎页 + 速览 + 最近回测列表
    - `01_market_overview.py`：多指数归一化曲线 + 行业排名 + 行业饼图 + 北向资金
    - `02_screener.py`：Top-N 表格 + 行业饼图 + 单股 K 线钻取 + 因子雷达 + 加自选
    - `03_watchlist.py`：持仓快照表（红涨绿跌着色）+ 持仓敞口 + 行业敞口 + 组合净值 + 异动提醒
    - `04_backtest.py`：参数侧栏 + 净值曲线 + 回撤 + 月度热力 + 交易明细 + 历史回测加载
    - `05_factor_research.py`：因子分布 + Top/Bottom + IC 时序 + ICIR + 五分位分组净值
    - `06_system.py`：数据更新状态 + 文件清单 + 隔离区监控 + 回测记录
  - ruff 配置：`apps/**/*.py` 豁免 N806/N816（Streamlit colA/colB 惯用）
- **Phase 5 Dashboard + 告警**：
  - `src/notify/email.py`：SMTP 邮件推送（可注入 SMTP factory，便于测试）
  - `src/notify/dingtalk.py`：钉钉 Webhook 推送
    - HMAC-SHA256 加签
    - text + markdown 两种消息类型
    - @ 指定手机号 / @所有人
  - `apps/dashboard.py`：Streamlit 主入口
  - `apps/pages/`：4 个子页面
    - `01_market_overview.py`：市场概览
    - `02_screener.py`：当日 Top 关注列表
    - `03_watchlist.py`：自选股监控
    - `04_backtest.py`：交互式策略回测
  - `scripts/daily_pipeline.py`：端到端调度脚本（cron / systemd 调用）
  - 7 个新增通知层单元测试（邮件 + 钉钉，全部 mock 真实 IO）
- **Phase 4 决策融合与信号**：
  - `src/screener/aggregator.py`：多策略加权聚合
    - 任一策略 sell 即出局（保守原则）
    - 同股多策略加权求和
    - `min_strategies_voted` 控制最低投票数
  - `src/risk/filters.py`：硬性过滤（ST / 退市 / 停牌 / 新上市 / 流动性）
  - `src/screener/ranker.py`：行业分散排序（单行业 ≤ K 只）
  - `src/screener/watchlist.py`：每日 Top-N 端到端
    - `DailyWatchlist` 容器
    - `build_watchlist`：聚合 → 过滤 → 排序 → 解释
    - `persist_signals`：写入 ``data/processed/signals/`` 分区表
    - Markdown 渲染
  - `stock-cli signal --date X` 子命令
  - 13 个新增 screener 测试
- **Phase 3 策略与回测**：
  - `src/strategies/base.py`：`Strategy` 抽象基类、`Signal` / `SignalSet` dataclass、参数指纹
  - 4 个原型策略：
    - `trend_ma`：短均线上穿长均线 + 量能放大
    - `macd_momentum`：MACD 金叉 + 柱状图由负转正
    - `oversold_rebound`：RSI 超卖 + 显著回撤后的均值回归
    - `industry_rotation`：行业动量轮动（行业内 top-K）
  - `src/strategies/__init__.py::discover_strategies` 自动发现机制
  - `src/backtest/constraints.py`：A股交易约束
    - T+1（当日买入不能当日卖出）
    - 涨跌停拒单（主板 10% / 创业板 / 科创板 20% / 北交所 30%）
    - 停牌跳过、ST 剔除、新上市 60 日剔除
    - 印花税 + 佣金（含最低 5 元）+ 滑点
  - `src/backtest/metrics.py`：全套绩效指标
    - 累计 / 年化收益、最大回撤、夏普、索提诺、卡玛
    - 胜率、盈亏比、平均持仓天数、换手率
    - Beta / Alpha / 信息比率
  - `src/backtest/engine.py`：事件驱动回测引擎
    - 逐日推进，开盘成交，应用全部约束
    - 持仓限制、score-weighted 权重、止损止盈、最大回撤熔断
    - `BacktestConfig` / `BacktestResult` / `run_backtest` / `save_run` / `load_run`
  - `src/backtest/report.py`：Markdown 回测报告生成
  - `stock-cli backtest -s STRATEGY --start X --end Y` 子命令
  - 41 个新增策略/回测单元测试，覆盖：
    - 4 个策略的合约一致性 + 参数指纹
    - **关键检查**：四个策略的"无未来函数"测试（同日期下用全量 vs 子集数据计算信号一致）
    - A股 9 类约束的正负样本
    - Metrics 指标对照已知样本
    - 回测端到端 + 持久化往返
- **Phase 2 因子计算**：
  - `src/indicators/technical.py`：MA / EMA / MACD / RSI / 布林带 / KDJ / ATR、量比、N 日新高低
  - `src/indicators/risk.py`：已实现波动率（年化）、平均成交额、换手率 z-score、回撤、下行波动率
  - `src/indicators/meta.py`：上市天数、市值、行业归一
  - `src/fundamentals/`：valuation (PE/PB/PEG)、profitability (ROE/ROA/毛利率)、growth (YoY/QoQ)、quality (现金流质量、债务比)
  - `src/sentiment/flow.py`：北向资金变化与百分比变化
  - `src/factors.py`：因子 orchestrator
    - `FactorSpec` 描述 + 默认 14 个因子（技术 12 + 风控 2）
    - `compute_factors(panel, *, factors, as_of)` 批量计算 + 截面切片
    - `factor_coverage` 覆盖率报告
  - 关键检查测试：覆盖率、按 as_of 切片、无未来函数（用历史数据子集对比同一日期因子值）
  - `stock-cli factors recompute --date X` / `factors coverage --date X` 子命令
  - 30 个新增因子单元测试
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
