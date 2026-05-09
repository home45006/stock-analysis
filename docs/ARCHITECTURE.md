# A股投资分析系统 — 系统架构设计文档

| 项目 | A股投资分析系统（stock-analysis） |
|---|---|
| 文档版本 | v1.0 |
| 编写日期 | 2026-05-09 |
| 状态 | 设计稿 |
| 适用读者 | 项目作者（个人开发者）、未来贡献者、复盘审阅者 |

---

## 0. 文档说明

本文档描述系统的**架构设计**而非实现细节。它回答四个问题：系统要做什么、由哪些部分组成、各部分如何协作、为什么这么选。具体的接口签名、参数清单、配置项详表放在 `docs/api/` 与 `docs/configs/` 中，不在本文档范围内。

---

## 1. 系统目标与非目标

### 1.1 业务目标

为波段/趋势风格的个人投资者提供一个**可解释、可回测、可审计**的 A股决策辅助系统。系统每天在收盘后处理全市场数据，输出选股候选、信号解释、风险告警，并支持任意策略在历史数据上的回测验证。

成功的标准有三条：信号可复现（同样输入产出同样输出）、信号可解释（每个建议附带触发原因）、策略可验证（每个策略有完整的回测报告）。

### 1.2 非目标

系统不追求高频交易（最小时间粒度为日线），不做实盘下单（仅做信号输出），不引入需要 GPU 的深度学习模型（保持 CPU 可跑），不构建多用户/多租户能力（单人单机使用）。这些边界让架构可以保持极简。

### 1.3 关键约束

A股市场的特殊性是架构必须正面应对的约束：T+1 交易、涨跌停限制、ST 股票特殊规则、停复牌、分红送转复权、财务数据按公告日对齐而非报告期。任何忽略这些约束的设计都会在实盘中失效。同时数据源 AKShare 是免费但有不稳定与限速风险的接口，系统必须容忍单次抓取失败、支持断点续传与缓存。

---

## 2. 架构总览

### 2.1 分层视图

系统采用经典的**六层分层架构**，自下而上分别是数据采集层、数据存储层、特征计算层、策略与回测层、决策融合层、应用与交互层。每一层只依赖其下层的接口，不跨层调用。

```mermaid
flowchart TB
    subgraph L6["L6 应用与交互层"]
        UI[Streamlit Dashboard]
        Notify[邮件/钉钉告警]
        CLI[CLI 命令行工具]
    end
    subgraph L5["L5 决策融合层"]
        Screener[多策略选股器]
        Risk[风控过滤器]
        Ranker[综合打分排序]
    end
    subgraph L4["L4 策略与回测层"]
        Strategy[策略库]
        Backtest[回测引擎]
        Metrics[绩效评估]
    end
    subgraph L3["L3 特征计算层"]
        TechInd[技术指标]
        Funda[基本面打分]
        Sentiment[资金/舆情因子]
    end
    subgraph L2["L2 数据存储层"]
        DuckDB[(DuckDB 查询层)]
        Parquet[(Parquet 文件)]
        Cache[(本地缓存)]
    end
    subgraph L1["L1 数据采集层"]
        Fetcher[AKShare Fetcher]
        Updater[增量更新器]
        Validator[数据校验]
    end

    L1 --> L2 --> L3 --> L4 --> L5 --> L6
```

### 2.2 设计原则

**单向数据流**。数据严格自下而上流动，上层不写下层。Dashboard 不能直接写数据库，必须通过明确的接口请求计算或读取。这避免了状态散落与隐式耦合。

**计算与存储分离**。所有原始与中间数据沉淀到 Parquet 文件，DuckDB 作为统一查询层。计算模块不直接读文件，统一通过 `loader.py` 的 SQL/DataFrame 接口访问数据。换存储引擎时只需改 `loader.py`。

**策略即插即用**。每个策略实现统一基类 `Strategy`，对外暴露 `generate_signals(df) -> SignalSet` 单一接口。新增策略不修改任何现有代码。

**可解释优于精度**。任何信号必须能用一句中文说清"为什么"。复杂模型（如机器学习分类器）只在能输出特征重要性的前提下使用。

**幂等与可重放**。所有数据更新与信号生成支持按日期重跑，结果一致。日志与中间结果留痕，便于事后复盘。

---

## 3. 模块设计

### 3.1 L1 数据采集层

数据采集层封装 AKShare，对上层屏蔽接口细节、限速、失败重试。核心组件是 `Fetcher`（无状态的接口封装）、`Updater`（有状态的增量更新调度器）、`Validator`（数据完整性校验）。

`Fetcher` 提供按数据类型分组的方法，例如 `fetch_kline_daily(code, start, end)`、`fetch_financial_report(code, period)`、`fetch_north_money(date)`。所有方法返回 pandas DataFrame，列名与单位在文档中固定。Fetcher 内置令牌桶限速（默认每秒 5 请求）和指数退避重试（最多 3 次）。

`Updater` 负责"今天该抓什么"。它读取上次更新元数据（保存在 `data/meta/last_update.json`），计算需要抓取的日期与股票范围，调用 Fetcher 完成抓取后写入 L2 存储层，并更新元数据。Updater 必须支持断点续传：如果中途失败，下次运行只补抓未完成部分。

`Validator` 在写入前做基本校验：日线 OHLCV 字段非空、价格大于零、High≥Low、成交量为非负整数。校验失败的数据进入 `data/quarantine/` 隔离区并记录告警，不污染主数据。

### 3.2 L2 数据存储层

存储层采用 **Parquet（列存文件） + DuckDB（嵌入式分析数据库）** 的组合。Parquet 提供压缩高、读取快、跨语言、易备份的物理存储；DuckDB 提供 SQL 查询能力且能直接查询 Parquet 文件，零导入成本。

物理目录结构按数据类型与日期分区：

```
data/
├── raw/                         # 原始抓取（保留以备追溯）
│   ├── kline_daily/year=2026/month=05/*.parquet
│   ├── financial/period=2026Q1/*.parquet
│   └── north_money/date=2026-05-08.parquet
├── processed/                   # 清洗复权后的标准数据
│   ├── kline_daily_qfq.parquet  # 前复权日线（全市场单文件）
│   ├── factors_daily.parquet    # 截面因子表
│   └── universe.parquet         # 可交易股票池快照
├── meta/
│   └── last_update.json         # 增量更新元数据
└── cache/                       # 计算中间结果（可清空）
```

对外暴露 `loader.py` 作为统一访问接口，例如：

```python
loader.get_kline(codes, start, end, adjust='qfq') -> pd.DataFrame
loader.get_factors(date, factor_names=None) -> pd.DataFrame
loader.query(sql) -> pd.DataFrame   # 透传到 DuckDB
```

任何上层模块不允许直接读 Parquet 文件，必须通过 loader。这给未来切换到 ClickHouse 或云存储留出空间。

### 3.3 L3 特征计算层

特征层把原始数据转换为可被策略消费的"因子"。每日产出一张**截面因子宽表** `factors_daily.parquet`，每行是一只股票一天，列是所有因子。这是后续所有策略与选股的统一输入。

因子分三大类。**技术指标**由 `indicators/technical.py` 用 ta-lib 与 pandas 实现，包括 MA/EMA/MACD/RSI/BOLL/KDJ/ATR、量比、换手率、N 日新高新低标记。**基本面打分**由 `fundamentals/scorer.py` 实现，输出 PE/PB 行业分位、ROE 趋势、营收&利润增速、现金流质量评分。**资金与舆情**由 `sentiment/` 实现，包括北向持股变化、龙虎榜上榜频率、近 5 日新闻情绪极性（可选 LLM 打分）。

因子计算严格遵守**无未来函数**原则：t 日的因子只能使用 t 日及之前的数据。基本面因子按公告日对齐，不按报告期对齐。代码层面通过 `as_of` 参数强制传入截止日期，禁止使用 `latest()` 这类无时间约束的函数。

### 3.4 L4 策略与回测层

策略层定义统一的 `Strategy` 基类，对外暴露三个方法：`generate_signals(date) -> SignalSet`（生成当日信号）、`describe(signal) -> str`（解释信号触发原因）、`config_schema() -> dict`（声明可配置参数）。

```mermaid
classDiagram
    class Strategy {
        <<abstract>>
        +name: str
        +generate_signals(date) SignalSet
        +describe(signal) str
        +config_schema() dict
    }
    class TrendMA {
        +short_window: int
        +long_window: int
    }
    class MACDMomentum {
        +fast: int
        +slow: int
        +signal: int
    }
    class OversoldRebound
    class IndustryRotation
    Strategy <|-- TrendMA
    Strategy <|-- MACDMomentum
    Strategy <|-- OversoldRebound
    Strategy <|-- IndustryRotation
```

`SignalSet` 是一个标准化的数据结构：`{code, action(buy/sell/hold), score, reason, generated_at}`。这是所有策略对外的唯一输出契约。

回测引擎选用 **vectorbt** 作为主框架（向量化、快、适合参数扫描），保留 backtrader 作为事件驱动场景的备选。回测引擎封装在 `backtest/engine.py`，对外接口为 `run_backtest(strategy, universe, start, end, capital, costs) -> BacktestResult`。

回测必须包含真实的交易成本：印花税（卖出 0.05%）、佣金（默认万 2.5，最低 5 元）、滑点（默认买卖各 0.1%）。同时强制实现三条约束：T+1（当日买入次日才能卖）、涨跌停拒单（涨停板买入失败、跌停板卖出失败）、停牌跳过。这三条任意缺失，回测结果都会偏离实盘。

绩效评估 `metrics.py` 计算累计收益、年化收益、最大回撤、夏普比、卡玛比、胜率、盈亏比，与基准（默认沪深300）对比。

### 3.5 L5 决策融合层

单一策略的信号往往噪声大。决策层负责把多个策略的信号融合为最终的"今日关注列表"。

`Screener` 收集所有启用策略当日的 `SignalSet`，按股票聚合：一只股票被几个策略同时看好、各自打多少分、触发原因是什么。`Risk` 过滤器在此之上做硬性剔除：剔除 ST/退市风险、停牌、上市不足 60 天、近期重大违规公告、流动性不足（日均成交额 < 5000 万）、波动过大（30 日年化波动率 > 80%）。`Ranker` 对剩余候选做综合打分排序，输出 Top N 关注列表。

融合公式默认采用加权平均：`final_score = Σ(strategy_weight × strategy_score)`。权重在 `config/strategies/weights.yaml` 中配置，便于回测调优。未来可替换为更复杂的组合优化器（如均值-方差优化），接口保持不变。

### 3.6 L6 应用与交互层

Dashboard 用 Streamlit 实现，至少包含市场概览、选股结果、自选股监控、策略回测四个页面。所有页面只调用 L2~L5 暴露的只读接口，不持有业务逻辑。这意味着 CLI 工具与 Web 界面共享同一套底层。

告警模块支持邮件（SMTP）与钉钉机器人 Webhook 两种渠道，默认在收盘后信号生成完成时推送。CLI 工具用 `typer` 实现，覆盖数据更新、回测、信号生成、报告导出四个常用动作，例如 `stock-cli update --since 2026-05-01`。

---

## 4. 数据模型

### 4.1 核心实体关系

```mermaid
erDiagram
    STOCK ||--o{ KLINE_DAILY : has
    STOCK ||--o{ FINANCIAL_REPORT : publishes
    STOCK ||--o{ FACTOR_DAILY : "computes per day"
    STOCK }o--|| INDUSTRY : "belongs to"
    STRATEGY ||--o{ SIGNAL : generates
    SIGNAL }o--|| STOCK : "refers to"
    BACKTEST_RUN ||--o{ TRADE : produces
    BACKTEST_RUN }o--|| STRATEGY : "tests"
```

### 4.2 关键表结构

`kline_daily_qfq`（前复权日线，全市场所有股票全部历史）的字段为：`date, code, open, high, low, close, volume, amount, turnover, is_trading`。`is_trading` 字段标记当日是否正常交易，停牌日期记为 0。

`factors_daily`（每日截面因子表）的字段为：`date, code` 主键，加上数十列因子。命名规范是 `{类别}_{指标}_{窗口}`，如 `tech_ma5`、`tech_rsi14`、`fund_pe_pct_ind`（行业 PE 分位）、`flow_north_5d_chg`。

`signals`（策略信号日志）的字段为：`generated_at, strategy_name, code, action, score, reason_json, params_hash`。`params_hash` 记录生成此信号时的策略参数版本，用于事后追溯。

`backtest_runs`（回测记录）的字段为：`run_id, strategy_name, params_json, universe, start, end, metrics_json, created_at`，配套 `backtest_trades` 记录每笔模拟交易。

### 4.3 时间一致性

所有时间字段统一用 UTC+8（A股交易所时区），日级数据用 `date` 类型而非 `timestamp`。任何跨日的滚动计算必须以"自然交易日"为单位（跳过周末与节假日），交易日历从 AKShare 获取后缓存到 `data/calendar.parquet`。

---

## 5. 关键流程

### 5.1 每日收盘后批处理

```mermaid
sequenceDiagram
    autonumber
    participant Cron as 调度器
    participant Up as Updater
    participant L2 as 存储层
    participant L3 as 特征层
    participant L4 as 策略层
    participant L5 as 融合层
    participant N as 通知

    Cron->>Up: 17:00 触发更新
    Up->>Up: 读取 last_update 元数据
    Up->>L2: 抓取并写入今日日线/资金流
    L2-->>Up: 写入完成
    Up->>L3: 触发因子重算 (today)
    L3->>L2: 读取近 N 日数据
    L3->>L2: 写入 factors_daily
    L3-->>L4: 通知策略层
    L4->>L4: 各策略并行 generate_signals
    L4->>L5: 推送 SignalSet 集合
    L5->>L5: 风控过滤 + 综合打分
    L5->>L2: 写入 signals 表
    L5->>N: 推送 Top N 关注列表
    N-->>Cron: 完成
```

整个流程需要在 17:00 启动后 15 分钟内完成，否则说明数据规模或计算复杂度需要优化。任意步骤失败都不影响下一日重跑。

### 5.2 策略回测流程

回测是离线、按需触发的。用户在 Dashboard 选定策略、参数、股票池、时间窗口后，请求被发送到 `backtest/engine.py`。引擎从 L2 拉取所需数据、调用策略生成完整时间段的信号、按 T+1 与涨跌停规则模拟撮合、计算绩效指标、写入 `backtest_runs` 表，最终返回结果给前端渲染净值曲线、回撤曲线、交易明细。

### 5.3 数据回溯与修正

A股财务数据存在事后修正（如年报追溯调整）。系统每日会重新拉取最近 N 个报告期的财务数据，与已有数据比对，差异超过阈值时记录到 `data/audit/financial_revisions.parquet` 并触发告警。这避免了"用了被修正前的数据做回测"的偏差。

---

## 6. 技术选型与权衡

| 决策点 | 选择 | 替代方案 | 权衡说明 |
|---|---|---|---|
| 数据源 | AKShare | Tushare / Wind | AKShare 免费、覆盖广、社区活跃；Tushare Pro 数据更规范但部分接口需积分；Wind 专业但贵 |
| 存储 | Parquet + DuckDB | SQLite / PostgreSQL / ClickHouse | DuckDB 零运维、原生支持 Parquet、列存查询飞快；PG 适合事务但 OLAP 慢；CH 强但单机过重 |
| 回测框架 | vectorbt（主） + backtrader（备） | zipline / bt | vectorbt 快且适合参数扫描；backtrader 贴近实盘事件驱动；zipline 老旧维护差 |
| 技术指标 | ta-lib | pandas-ta / 手写 | ta-lib 是行业标准、C 实现、快；pandas-ta 纯 Python 慢；手写易错 |
| Web | Streamlit | Dash / FastAPI+Vue | Streamlit 几十行出原型；Dash 自由度高但模板代码多；前后端分离对单人项目过重 |
| 调度 | APScheduler + cron | Airflow / Prefect | 单人单机不需要 DAG 引擎，cron + Python 足够 |
| 配置 | yaml + pydantic | json / toml | yaml 可读性好，pydantic 提供类型校验 |
| 包管理 | uv | poetry / pip | uv 速度快、锁文件稳定、未来已来 |

每一处选择都符合"对单人项目最简、对未来扩展不挡路"的原则。任何一项要替换，影响面被限制在一两个模块内。

---

## 7. 部署与运行

### 7.1 部署形态

系统设计为**单机单用户**部署，运行在用户本机或一台个人云服务器上。无容器化是默认选项；如果用户希望隔离环境，提供 Dockerfile 但不强制。

启动方式有三种：`stock-cli update` 触发数据更新，`stock-cli signal` 触发当日信号生成，`streamlit run apps/dashboard.py` 启动 Dashboard。生产环境用 cron 在每日 17:00 触发前两个命令、Dashboard 用 `tmux` 或 `systemd` 常驻。

### 7.2 资源需求

冷启动全市场约 5000 只股票、10 年日线、Parquet 压缩后约 2-3 GB；财务数据约 500 MB；因子表约 1 GB。日常运行内存占用 < 2 GB，CPU 4 核足够。回测大规模参数扫描时可能短时打满 CPU。

### 7.3 可观测性

系统通过 `loguru` 输出结构化日志到 `logs/`，按天滚动。关键指标（每日抓取股票数、失败重试数、信号数、回测耗时）写入 `metrics/daily.parquet`，Dashboard 提供"系统健康"页面展示。任何异常通过告警渠道推送。

---

## 8. 性能、可靠性、可扩展性

### 8.1 性能目标

- 单只股票任意时间段日线查询 < 500 ms
- 全市场日因子重算 < 5 分钟
- 端到端"收盘后流水线" < 15 分钟
- 单策略 5 年全市场回测 < 30 秒（vectorbt 向量化）

性能不达标时优先用 DuckDB 的列存与并行能力优化，其次考虑因子缓存与增量计算，最后才考虑改架构。

### 8.2 可靠性策略

数据采集层的限速与重试已经覆盖接口级失败。文件系统层面，所有写入采用"写临时文件 → fsync → 原子 rename"模式，防止断电导致半截文件。每周自动备份 `data/processed/` 与 `data/meta/` 到外部位置（用户配置）。

### 8.3 扩展点

未来可能的扩展方向已经在架构中预留接口。**数据源切换**只需新增 `Fetcher` 子类。**新策略**实现 `Strategy` 基类即可被自动发现。**新存储引擎**只需替换 `loader.py` 实现。**实盘对接**可在 L6 之上加一个独立的 `executor` 模块订阅 `signals` 表，不影响现有任何代码。**多账户/多组合**可通过引入 `portfolio_id` 字段在 L5 之上加一层路由实现，但这超出当前 v1.0 范围。

---

## 9. 风险与缓解

| 风险 | 影响 | 缓解措施 |
|---|---|---|
| AKShare 接口变更或限流加严 | 数据更新中断 | 数据源抽象层；保留原始抓取留底；启用 Tushare 备用通道 |
| 财务数据事后修正 | 回测引入未来偏差 | 每日比对修正记录；回测以"当时可知"数据为准 |
| 复权处理错误 | 技术指标全部失真 | 用 AKShare 自带的前复权数据；增加对照单元测试 |
| 策略过拟合 | 回测好看实盘亏损 | 强制走出样本测试；参数敏感性分析；纸面跟踪 1-3 月 |
| 政策黑天鹅 | 系统信号失效 | 风控层硬性熔断（最大单日回撤、最大持仓集中度） |
| 系统失败用户照单全收 | 投资损失 | UI 显式标注"参考性质"；每个信号附带"反对意见"展示 |

---

## 10. 演进路径

**v1.0（当前文档）**：单机、日级、Streamlit Dashboard、四类基础策略、纸面跟单。

**v1.5**：增加分钟级数据支持（应对波段进出场时机）、引入因子分析报告（IC/IR、分组回测）、策略组合优化器（均值-方差、风险平价）。

**v2.0**：可选的实盘对接（券商 API）、多账户支持、移动端通知优化、引入轻量机器学习模型（XGBoost）做截面排序但保持特征可解释。

**v3.0（远期）**：可能引入事件驱动架构（Kafka/Redis Streams）支持准实时信号、多用户 SaaS 化（如果用户希望开放给朋友）。这一步会重写部分模块，因此当前架构只保留"不挡路"而不主动适配。

---

## 11. 附录

### 11.1 术语表

**前复权**：以最新价格为基准向历史调整，消除分红送转导致的价格断层，技术分析必须使用的口径。**T+1**：当日买入的股票次日才能卖出。**未来函数**：在 t 日的计算中使用了 t 日之后才知道的信息，会导致回测结果虚高。**IC/IR**：信息系数与信息比率，因子有效性的统计指标。**夏普比**：超额收益除以波动率，衡量风险调整后的收益。

### 11.2 决策日志

任何后续对架构的重大调整应在 `docs/adr/` 目录下以 ADR（Architecture Decision Record）格式记录，包含背景、选项、决定、后果四要素。这保证未来回头看时知道"当初为什么这么做"。

### 11.3 待办

本文档落地需要后续配套产出：模块详细接口文档、配置项详表、运维手册、回测报告模板、ADR 起始记录。这些不阻塞代码开发但需要在 v1.0 发布前补齐。

---

> **声明**：本系统为个人决策辅助工具，所有信号、回测、报告均不构成投资建议。投资有风险，决策需独立。
