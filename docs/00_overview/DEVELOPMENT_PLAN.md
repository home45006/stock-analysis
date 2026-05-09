# 开发计划

> 把架构与文档转化为可执行的开发任务。每阶段有清晰的目标、任务、依赖、验收标准、风险与产出。按这份计划走，第 6 周末能跑出端到端 MVP，第 12 周达到 v1.0 发布候选状态。

---

## 1. 总览

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4 ──► Phase 5 ──► Phase 6
项目初始化   数据底座     因子计算     策略回测     决策融合     Dashboard     验证上线
0.5 天      3 天        3 天        5-7 天      2-3 天      3-4 天       1-3 月
```

| 阶段 | 名称 | 工时 | 输出版本 | 关键里程碑 |
|---|---|---|---|---|
| Phase 0 | 项目初始化 | 0.5 天 | — | 项目骨架可跑通 hello |
| Phase 1 | 数据底座 | 3 天 | v0.1.0 | 能查任意股票任意时段日线 |
| Phase 2 | 因子计算 | 3 天 | v0.2.0 | 每日产出截面因子宽表 |
| Phase 3 | 策略与回测 | 5–7 天 | v0.3.0 | 4 个策略完成 5 年回测 |
| Phase 4 | 决策融合与信号 | 2–3 天 | v0.4.0 | 每日产出 Top 20 关注列表 |
| Phase 5 | Dashboard + 告警 | 3–4 天 | v0.5.0 | 端到端自动化跑通 |
| Phase 6 | 验证与上线 | 持续 1–3 月 | v1.0.0 | 纸面跟单后小资金实盘 |

**总工时（编码部分）**：约 17–22 个全职工作日。如果按业余晚上 + 周末 2-3 小时算，约 6–8 周完成 Phase 0–5。

**关键约束**：
- Phase 1 没完成不能开始 Phase 2，依此类推（强依赖）
- Phase 3 是项目成败关键，时间预算可超不可省
- Phase 6 不能跳过——任何不经纸面验证的策略都不能上实盘

---

## Phase 0 — 项目初始化（0.5 天）

### 目标
把"打开 IDE 就能写代码"的全部脚手架准备好。

### 任务清单

| # | 任务 | 验收 |
|---|---|---|
| 0.1 | `git init` + 创建 GitHub 仓库 | 远程仓库可推送 |
| 0.2 | 用 uv 初始化 Python 项目，Python 3.11+ | `uv run python -V` 输出版本 |
| 0.3 | 添加核心依赖：pandas、numpy、duckdb、akshare、pydantic、pydantic-settings、loguru、typer | `uv sync` 通过 |
| 0.4 | 添加开发依赖：ruff、black、mypy、pytest、pytest-cov、pre-commit | 同上 |
| 0.5 | 创建标准目录（参考 `PROJECT_STRUCTURE.md`） | `tree -L 2 src/` 输出符合预期 |
| 0.6 | 配置 `pyproject.toml`（ruff/black/mypy/pytest 配置） | `ruff check .` 无 lint 错误 |
| 0.7 | 配置 `.gitignore` + `.pre-commit-config.yaml` | `pre-commit install` 成功 |
| 0.8 | 实现 `src/settings.py`（pydantic-settings 加载 yaml + env） | 单元测试覆盖 |
| 0.9 | 实现 `src/exceptions.py`（异常基类） | — |
| 0.10 | 实现 `src/cli.py` 骨架（typer，含 `stock-cli hello`） | `stock-cli hello` 能跑 |
| 0.11 | 写第一个 smoke test：`tests/unit/test_smoke.py` | `pytest -q` 通过 |
| 0.12 | 第一次 commit：`chore(init): 项目骨架初始化` | git log 有记录 |

### 依赖
无前置。

### 风险
- **uv / ta-lib 安装坑**：ta-lib 是 C 扩展，macOS 用 `brew install ta-lib` 后再装 Python 包；Linux 需要 `apt-get install ta-lib`
- **缓解**：先把 ta-lib 装好再 `uv add`

### 产出
- 一个能 `uv sync && pytest && pre-commit run --all-files` 全绿的项目骨架
- `CHANGELOG.md` 记录初始化

---

## Phase 1 — 数据底座（3 天）

### 目标
建立可靠、可重复、可增量更新的数据管道。"数据可信"是后续一切的基石。

### 任务清单

#### Day 1：Fetcher

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 1.1 | 实现 `Fetcher` 接口（抽象基类 + AKShare 实现） | 2h | 接口对外稳定 |
| 1.2 | 实现限速器（令牌桶，5 req/s 默认） | 1h | 单元测试模拟突发 100 请求验证不超速 |
| 1.3 | 实现指数退避重试（最多 3 次） | 1h | mock 失败响应验证重试次数 |
| 1.4 | 实现 `fetch_kline_daily(code, start, end)` | 1h | 抓贵州茅台 1 年数据成功 |
| 1.5 | 实现 `fetch_stock_basic()` 全市场基本信息 | 1h | 拿到 5000+ 只股票 |
| 1.6 | 实现 `fetch_calendar()` 交易日历 | 0.5h | 能区分周末与节假日 |

#### Day 2：Validator + Storage

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 1.7 | 实现 `Validator` 框架（HARD/SOFT 双层） | 1h | 基类 + 规则注册机制 |
| 1.8 | 实现 kline_daily 的 K1-K8 HARD 规则 | 2h | 每条规则有正负样本测试 |
| 1.9 | 实现 financial 的 F1-F5 HARD 规则 | 1h | 同上 |
| 1.10 | 实现 Parquet 写入工具（schema 强校验、原子写） | 2h | 写入失败时主表不被污染 |
| 1.11 | 实现 DuckDB 初始化与 Parquet 视图注册 | 1h | DuckDB 能 `SELECT FROM 'data/.../kline.parquet'` |
| 1.12 | 实现 `Loader.get_kline / get_universe / get_calendar` | 2h | 单元测试覆盖 |

#### Day 3：Updater + CLI

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 1.13 | 实现 `Updater`（增量 + 断点续传 + 元数据维护） | 3h | 中断重跑能续传 |
| 1.14 | 实现 `fetch_financial_report` + 按 ann_date 入库 | 2h | 财务表按公告日对齐 |
| 1.15 | 实现 `fetch_north_money` + `fetch_dragon_tiger` | 2h | 数据落表 |
| 1.16 | 实现 CLI：`stock-cli init --since DATE` 与 `stock-cli update` | 1h | 命令可跑 |
| 1.17 | 端到端验证：全量初始化最近 3 年 + 每日增量 | — | 数据齐全 |

### 依赖
Phase 0 完成。

### 验收（Phase Exit Criteria）

- [ ] `loader.get_kline('600519', '2025-01-01', '2025-12-31')` 在 100ms 内返回
- [ ] 全市场单日截面查询（`get_universe`）在 200ms 内
- [ ] `stock-cli update` 增量更新能在 5 分钟内跑完一日数据
- [ ] 至少 3 年完整数据落入 `data/processed/`
- [ ] Validator 单元测试覆盖率 > 90%
- [ ] 核心 loader 接口的回归测试快照已生成

### 风险

| 风险 | 缓解 |
|---|---|
| AKShare 限流被封 | 严格遵守 5 req/s；批量接口优先 |
| ta-lib 装不上 | 走 docker 备用方案；或临时用 pandas-ta |
| DuckDB 读 Parquet 偶发慢 | 检查文件大小，必要时调整行组与分区 |
| 财务数据格式异常 | Validator 软规则记录，不阻断主流程 |

### 产出
- v0.1.0 tag
- CHANGELOG 更新
- 第一次跑通的 commit message：`feat(data): 数据底座 v0.1.0 端到端跑通`

---

## Phase 2 — 因子计算（3 天）

### 目标
把"看什么"标准化。每日产出截面因子宽表 `factors_daily.parquet`，作为后续策略的统一输入。

### 任务清单

#### Day 1：技术指标 + 风控因子

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 2.1 | `indicators/technical.py`：MA/EMA/MACD/RSI/BOLL/KDJ/ATR | 3h | 每个指标对照人工计算的金标准结果 |
| 2.2 | 量比、换手率、N 日新高新低 | 1h | 同上 |
| 2.3 | `indicators/risk.py`：波动率、流动性、回撤 | 2h | 边界场景（停牌、上市初期）正确 |
| 2.4 | `indicators/meta.py`：行业、市值、上市天数 | 1h | — |

#### Day 2：基本面 + 资金舆情

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 2.5 | `fundamentals/valuation.py`：PE/PB/PEG | 2h | 财务数据按 ann_date 对齐验证 |
| 2.6 | `fundamentals/profitability.py`：ROE-TTM | 2h | 同上 |
| 2.7 | `fundamentals/growth.py`：营收/利润增速 | 1h | 同上 |
| 2.8 | `fundamentals/quality.py`：现金流质量 | 1h | 同上 |
| 2.9 | `sentiment/flow.py`：北向 + 主力净流入 | 2h | 包含 fillna 策略 |

#### Day 3：因子编排 + 命令行

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 2.10 | 实现因子计算 orchestrator（统一调度所有因子） | 3h | 能并行计算 |
| 2.11 | 实现 `factors_daily.parquet` 写入（截面宽表） | 2h | schema 校验通过 |
| 2.12 | 实现 `stock-cli factors recompute --date YYYY-MM-DD --factor NAME` | 1h | 支持单因子重算 |
| 2.13 | 实现因子覆盖率报告（每个因子非空率） | 1h | 报告产出 |
| 2.14 | 端到端验证：跑近 30 天的因子，检查覆盖率 | 1h | > 90% |

### 依赖
Phase 1 完成。

### 验收

- [ ] 全市场单日因子重算 < 5 分钟
- [ ] 所有因子已在 `FACTOR_BOOK.md` 登记，命名符合规范
- [ ] 每个因子的覆盖率 > 90%（停牌/新股除外）
- [ ] `factors_daily` 表的 schema 与文档一致
- [ ] **关键检查**：抽查 5 个历史日期，对比"当时算的因子"与"用 as_of 重算的因子"完全一致（无未来函数）
- [ ] 单元测试覆盖率 > 85%

### 风险

| 风险 | 缓解 |
|---|---|
| ta-lib 与 pandas 在边界场景结果不一致 | 写对照测试 |
| 财务数据缺失导致基本面因子大量 NaN | 业务接受；下游策略容忍 NaN |
| 行业分类历史变更 | 用历史快照对齐 |

### 产出
- v0.2.0 tag
- 一份因子有效性初步报告（`data/factor_research/initial_report.md`）

---

## Phase 3 — 策略与回测（5–7 天，最关键阶段）

### 目标
把"怎么做"可验证化。建好回测引擎后实现 4 个原型策略，每个都通过完整的回测验证清单。

> **此阶段时间预算可超不可省**。回测错了，后面所有信号都是错的。

### 任务清单

#### Day 1–2：回测引擎核心

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 3.1 | 实现 `Strategy` 基类 + `SignalSet` / `Signal` dataclass | 2h | 基类符合 `strategy-base-api.md` |
| 3.2 | 实现 `BacktestConfig` + 参数校验 | 1h | pydantic 校验完整 |
| 3.3 | 实现回测引擎核心（vectorbt 封装） | 4h | 能跑通最简单的"持有不动"基准 |
| 3.4 | 实现 A股约束模块：`EnforceT1` | 2h | 单元测试：当日买当日不能卖 |
| 3.5 | 实现 `EnforcePriceLimit`（涨跌停拒单） | 2h | 单元测试：涨停板模拟买入失败 |
| 3.6 | 实现 `EnforceSuspension`（停牌跳过） | 1h | 单元测试覆盖 |
| 3.7 | 实现 `ExcludeST` + `ExcludeNewListing` 过滤 | 1h | 同上 |
| 3.8 | 实现 `EnforceCosts`（印花税 + 佣金 + 滑点） | 2h | 与手算账单对比 |
| 3.9 | 实现 `EnforcePositionLimits`（仓位、单只上限）| 1h | 同上 |

#### Day 3：绩效与验证

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 3.10 | 实现 `Metrics`（年化、夏普、卡玛、回撤等全套指标） | 3h | 每个指标对照已知样本 |
| 3.11 | 实现回测验证清单自动检查（HARD 全部，SOFT 警告） | 2h | 任一 HARD 不过抛 `BacktestValidationError` |
| 3.12 | 实现回测结果持久化（`data/backtest/runs/{run_id}/`） | 1h | 能 `load_run(run_id)` 重读 |
| 3.13 | 实现 `BacktestResult` 与 Markdown 报告生成 | 2h | 报告符合 `BACKTEST_REPORT_TEMPLATE.md` |

#### Day 4–5：4 个策略实现

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 3.14 | 实现 `trend_ma`（含单元测试 + 描述函数） | 3h | 已知输入产生已知信号 |
| 3.15 | 跑 trend_ma 5 年回测（沪深300） + 出报告 | 1h | 验证清单全过 |
| 3.16 | 实现 `macd_momentum` | 2h | — |
| 3.17 | 跑 macd_momentum 5 年回测 + 出报告 | 1h | — |
| 3.18 | 实现 `oversold_rebound` | 2h | — |
| 3.19 | 跑 oversold_rebound 5 年回测 + 出报告 | 1h | — |
| 3.20 | 实现 `industry_rotation` | 3h | 含周度再平衡逻辑 |
| 3.21 | 跑 industry_rotation 5 年回测 + 出报告 | 1h | — |

#### Day 6–7：参数扫描 + 走出样本

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 3.22 | 实现 `run_grid` 参数扫描接口 | 2h | 10×10 网格能跑 |
| 3.23 | 对每个策略做参数敏感性分析 | 4h | 输出敏感性热力图 |
| 3.24 | 走出样本测试（in-sample 70% / oos 30%） | 3h | 差异 < 30% 才进策略池 |
| 3.25 | 实现 `stock-cli backtest` CLI 命令 | 1h | 命令可跑 |
| 3.26 | 总结：4 份回测报告 + 1 份策略对比 | 2h | 进 `STRATEGY_BOOK.md` |

### 依赖
Phase 2 完成。

### 验收

- [ ] 4 个策略各完成 5 年回测，验证清单**全部 HARD 项通过**
- [ ] 单策略 5 年沪深300 回测 < 10 秒
- [ ] 4 份回测报告符合 `BACKTEST_REPORT_TEMPLATE.md`
- [ ] 4 个策略的走出样本差异 < 30%（过拟合的策略**不进 v1.0**）
- [ ] `STRATEGY_BOOK.md` 中每个策略的"历史回测概览"已填入真实数据
- [ ] 测试覆盖率 > 90%（回测引擎部分）

### 风险

| 风险 | 缓解 |
|---|---|
| 回测结果异常好（虚高） | 立即检查验证清单；让人帮你看一眼 |
| 走出样本差异巨大（过拟合） | 调整参数搜索空间，或暂时下线该策略 |
| vectorbt 性能不达预期 | 优化数据预加载；降低 universe 规模 |
| A股约束实现 Bug | 写大量边界测试：涨停日、停牌日、ST 摘帽日 |

### 产出
- v0.3.0 tag
- 4 份回测报告（`data/backtest/runs/{run_id}/REPORT.md`）
- 策略对比文档
- ADR 0006：哪些策略进 v1.0、哪些被淘汰、为什么

---

## Phase 4 — 决策融合与信号（2–3 天）

### 目标
把多策略信号融合为每日"Top 20 关注列表"，加风控过滤、行业分散，写入 signals 表，准备好供 Dashboard 与告警消费。

### 任务清单

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 4.1 | 实现 `Screener.aggregate(strategies, as_of)` 多策略聚合 | 3h | 同股多策略加权求和正确 |
| 4.2 | 实现 `Risk.filter(signals)` 硬性过滤 | 2h | ST/停牌/新股/流动性全过滤 |
| 4.3 | 实现 `Ranker.rank()` + 行业分散逻辑 | 2h | 单行业不超过 5 只 |
| 4.4 | 实现 `DailyWatchlist` 写入 + 解释生成 | 2h | 每只股票有人话解释 |
| 4.5 | 实现 `signals` 表持久化 | 1h | 主键去重 |
| 4.6 | 实现 `stock-cli signal --date YYYY-MM-DD` | 1h | 命令可跑 |
| 4.7 | 端到端验证：跑过去 5 个交易日，对比信号变化 | 2h | 信号合理 |

### 依赖
Phase 3 完成。

### 验收

- [ ] 收盘后整套流水线（更新数据 → 重算因子 → 生成信号）< 15 分钟
- [ ] 每日 Top 20 关注列表落表 + 人话解释完整
- [ ] 历史回放：取过去 30 个交易日跑一遍，输出可解释、不重复
- [ ] 单元测试覆盖率 > 80%

### 风险

| 风险 | 缓解 |
|---|---|
| 多策略冲突（同股票一个 buy 一个 sell）| 显式定义优先级或冲突时投票 |
| 风控过滤太严，无信号产出 | 单测每个过滤项的覆盖率 |
| 权重设置不合理 | 后期可在 v1.5 引入组合优化器 |

### 产出
- v0.4.0 tag
- 30 天历史信号回放报告

---

## Phase 5 — Dashboard + 告警（3–4 天）

### 目标
让信号能"看得到"和"推得到"。这是用户实际使用系统的入口。

### 任务清单

#### Day 1：Dashboard 框架 + 市场概览

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 5.1 | Streamlit 多页面框架 + 路由 + 主题 | 2h | 启动后能切换页面 |
| 5.2 | 实现"市场概览"页（指数 + 行业涨跌 + 北向资金） | 4h | 页面可看 |

#### Day 2：选股 + 自选

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 5.3 | "选股结果"页：今日 Top 20 + 信号说明 + 一键加自选 | 4h | 交互可用 |
| 5.4 | "自选股监控"页：持仓快照 + 异常告警 | 3h | 显示成本/浮盈 |

#### Day 3：回测 + 告警

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 5.5 | "策略回测"页：选策略 + 参数 + 实时跑回测 | 4h | 5 分钟内出结果 |
| 5.6 | 实现邮件推送（SMTP） | 2h | 收到测试邮件 |
| 5.7 | 实现钉钉 Webhook 推送 | 1h | 收到测试消息 |

#### Day 4：调度 + 集成

| # | 任务 | 工时 | 验收 |
|---|---|---|---|
| 5.8 | 配置 cron / APScheduler 调度（17:00 更新 → 17:30 推送） | 2h | 自动跑通 |
| 5.9 | 实现"系统健康"页面（数据更新状态、错误数）| 2h | 一目了然 |
| 5.10 | 端到端演练：模拟一个完整工作日 | 2h | 全流程顺畅 |

### 依赖
Phase 4 完成。

### 验收

- [ ] Dashboard 4 个页面全部可用
- [ ] 邮件 + 钉钉两个渠道都能收到信号推送
- [ ] cron 自动调度，连续运行 3 天无故障
- [ ] 端到端：17:00 触发 → 17:15 收到推送，全程无人工干预

### 风险

| 风险 | 缓解 |
|---|---|
| Streamlit 性能慢 | 用 `@st.cache_data` 缓存重计算 |
| 邮件被反垃圾拦截 | 用授权码 + 知名邮箱（QQ/Gmail） |
| 调度漂移 | 用 `systemd` 而非 `cron` 增加自愈 |

### 产出
- v0.5.0 tag
- 一份运行手册（`docs/07_ops/DEPLOYMENT.md` 第一稿，P1 文档）

---

## Phase 6 — 验证与上线（持续 1–3 月）

### 目标
**不写代码，只验证系统**。系统能跑通不等于策略能赚钱。这一阶段是从"作品"到"工具"的关键。

### 阶段任务

#### 第 1 个月：纸面跟单

| # | 任务 | 频率 |
|---|---|---|
| 6.1 | 每天检查推送的关注列表，"假装"按系统建议下单 | 每日 |
| 6.2 | 记录每笔虚拟交易（日期、价格、数量） | 每日 |
| 6.3 | 周末做一次周复盘，按 `INVESTMENT_JOURNAL_TEMPLATE.md` | 每周 |
| 6.4 | 记录系统问题（信号噪声、漏机会、Bug） | 持续 |

#### 第 2 个月：调优与小补丁

| # | 任务 | 触发条件 |
|---|---|---|
| 6.5 | 修复发现的 Bug（不动核心架构） | 每周一发车 |
| 6.6 | 调整融合权重（如 oversold_rebound 表现差就降权重） | 月度复盘后 |
| 6.7 | 补 P1 文档（部署、备份恢复、Dashboard 使用指南） | 每周补一份 |
| 6.8 | 性能优化（如发现某流程慢）| 按需 |

#### 第 3 个月：实盘小试

| # | 任务 | 前提 |
|---|---|---|
| 6.9 | 用最小资金（账户的 5–10%）按系统信号实盘 | 纸面跟单收益跑赢沪深300 |
| 6.10 | 严格执行风控规则（不加仓、不抗单）| — |
| 6.11 | 月度对比：实盘 vs 纸面跟单 vs 系统理论收益 | — |
| 6.12 | 满足"实盘 3 个月正收益 + 最大回撤 < 系统熔断线"才升级到正式仓位 | — |

### 验收（v1.0 发布候选）

- [ ] 至少 1 个月纸面跟单完成，月度复盘 ≥ 4 篇
- [ ] 系统连续运行 30 天无重大故障
- [ ] 4 个策略中至少 2 个表现达到回测预期 80%
- [ ] 关键 P1 文档补齐（部署、备份、CLI/Dashboard 使用指南）
- [ ] CHANGELOG 完整记录所有变更
- [ ] 个人能用自己的话说清"为什么相信这个系统"

满足后打 **v1.0.0** tag。

### 风险

| 风险 | 缓解 |
|---|---|
| 纸面跟单成绩好就急着满仓 | **严格执行 5–10% 试水规则** |
| 系统亏钱就改策略追逐 | 月度才允许调整；不允许日内调参 |
| 心理崩溃（连续止损）| 提前写好"如果回撤 X% 我会怎么做"的应对脚本 |
| 系统跑出过拟合的好成绩 | 至少跨 1 个完整季度才相信 |

### 产出
- v1.0.0 tag
- 投资复盘日志库（每周一篇，每月一篇汇总）
- 教训库 `lessons.md` 持续累积

---

## 横切实践（每个阶段都适用）

### 每天的开发节奏

```
15-30 min  早晨快速回顾：昨天提交、今日要做什么
60-90 min  写代码（番茄钟）+ 单元测试
15 min     提交代码（小颗粒度，单一意图）
重复...
30 min     收工前：CHANGELOG 更新 + 推送
```

### 提交频率
- 每完成一个原子任务（如"实现 RSI 指标 + 测试"）就 commit
- 每天至少推送一次到远程
- 每完成一个 Phase 打 tag + 更新 CHANGELOG

### 测试策略
- 写一个公开函数，立刻写至少 3 个单元测试（正常 + 边界 + 异常）
- 每个 Phase 末跑全量测试 + 覆盖率检查
- pre-commit 强制 unit test 通过

### 文档同步
- 改了接口 → 同 PR 改 `02_api/`
- 加了配置 → 同 PR 改 `CONFIG_REFERENCE.md`
- 加了因子 → 同 PR 改 `FACTOR_BOOK.md`
- 加了策略 → 同 PR 改 `STRATEGY_BOOK.md`
- 做了不可逆决定 → 写 ADR

---

## 全局风险

### 进度类
- **过度工程**：定时问自己"这个特性 v1.0 真的需要吗？"，能砍则砍
- **完美主义**：先求"能跑"，再求"好看"
- **业余时间不稳定**：每周保留 1-2 个晚上 + 周末半天最稳

### 技术类
- **AKShare 接口失效**：随时准备切到 Tushare（已有抽象层）
- **vectorbt 升级破坏 API**：锁定版本，升级前充分测试
- **数据量增长超预期**：DuckDB 在 32GB 内存内仍可应对

### 心理类
- **看不到回报**：开发 8 周才能跑端到端，要有耐心
- **怀疑自我**：每周写日志的习惯能帮你看清进展
- **诱惑跳过验证**：纸面跟单 = 系统的最后一道防线，绝不能跳

---

## 里程碑甘特图（理想节奏）

```
Week  1: ──█ Phase 0
Week  1-2: ─███ Phase 1 (数据底座)
Week  2-3: ─███ Phase 2 (因子)
Week  3-5: ──███████ Phase 3 (策略+回测，最关键)
Week  5: ────███ Phase 4 (融合)
Week  6: ─────████ Phase 5 (Dashboard+告警)
Week  7-18: ──────────────████████ Phase 6 (纸面+实盘验证)
                                                              ↑
                                                          v1.0.0
```

---

## 立即可启动的 Phase 0 任务清单

如果想现在动手，这是 Phase 0 的细化清单（拷过去就能用）：

```bash
# 1. 创建并进入目录
cd /Users/zhangdawei/david/cowork/stock-analysis

# 2. 初始化 git
git init
git add .
git commit -m "chore(init): 初始项目文档与方案"

# 3. 安装 uv（如未安装）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 4. 用 uv 初始化 Python 项目
uv init --python 3.11
uv add pandas numpy duckdb akshare pydantic pydantic-settings loguru typer pyarrow
uv add --dev ruff black mypy pytest pytest-cov pre-commit

# 5. 创建目录结构（参考 PROJECT_STRUCTURE.md）
mkdir -p src/{data,indicators,fundamentals,sentiment,strategies,backtest,screener,risk,notify}
mkdir -p tests/{unit,integration,regression,fixtures}
mkdir -p config/strategies apps notebooks scripts logs

# 6. 配置 ruff/black/mypy（写入 pyproject.toml）
# ... 见 CODING_STYLE.md

# 7. 配置 pre-commit
pre-commit install

# 8. 跑 smoke test
echo "def test_smoke(): assert 1 == 1" > tests/unit/test_smoke.py
uv run pytest

# 9. 第一个 commit
git add .
git commit -m "chore(init): 项目骨架初始化"
```

---

## 与文档的对应关系

本计划严格基于已交付的 P0 文档：

| 计划阶段 | 主要参考文档 |
|---|---|
| Phase 0 | `CODING_STYLE.md`, `GIT_WORKFLOW.md`, `PROJECT_STRUCTURE.md` |
| Phase 1 | `MARKET_RULES.md`, `DATA_DICTIONARY.md`, `DATA_QUALITY_RULES.md`, `data-loader-api.md` |
| Phase 2 | `FACTOR_BOOK.md`, `DATA_DICTIONARY.md` |
| Phase 3 | `STRATEGY_BOOK.md`, `BACKTEST_VALIDATION.md`, `strategy-base-api.md`, `backtest-api.md`, `BACKTEST_REPORT_TEMPLATE.md` |
| Phase 4 | `signal-schema.md`, `ARCHITECTURE.md` (L5 章节) |
| Phase 5 | `CONFIG_REFERENCE.md`, `ARCHITECTURE.md` (L6 章节) |
| Phase 6 | `INVESTMENT_JOURNAL_TEMPLATE.md` |

每个阶段开始前，对应文档至少通读一遍。

---

## 修订历史

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-09 | v1.0 | 初版，基于 P0 文档制定 |
