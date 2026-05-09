# 项目文档体系规划

> 本文档定义 stock-analysis 项目所需的全部文档、优先级、内容大纲与产出顺序。目的是让"什么时候该写什么文档"有据可循，避免"代码堆出来才发现没人看得懂"。

---

## 0. 文档分级原则

按"不写它项目就跑不动"的紧迫程度分三档：

- **P0 必须有**：开发开始前或开始时就要落地，缺了它一定会出问题
- **P1 应该有**：保证质量与长期可维护性，v1.0 发布前补齐
- **P2 可选**：规模扩大、多人协作、对外开放时再做

每份文档都标明：**目的、目标读者、关键内容、产出时机、所在路径**。

---

## 1. 文档全景图

> 状态：✅ 已完成 · 🔄 进行中 · ⬜ 待补

```
stock-analysis/
├── README.md                     # ✅ 项目首页（P0）
├── CHANGELOG.md                  # ✅ 变更日志（P0）
├── PROJECT_PLAN.md               # ✅ 项目方案
└── docs/
    ├── ARCHITECTURE.md           # ✅ 系统架构
    ├── DOCUMENTATION_PLAN.md     # ✅ 本文档
    ├── 00_overview/
    │   └── ROADMAP.md            # ⬜ P1 - 里程碑与版本规划
    ├── 01_architecture/
    │   ├── adr/                  # ✅ P0 - 架构决策记录
    │   │   ├── README.md         # ✅
    │   │   ├── 0001-storage-duckdb.md          # ✅
    │   │   ├── 0002-backtest-vectorbt.md       # ✅
    │   │   ├── 0003-data-source-akshare.md     # ✅
    │   │   ├── 0004-factor-wide-table.md       # ✅
    │   │   └── 0005-single-machine-deploy.md   # ✅
    │   └── module-design/        # ⬜ P1 - 各模块详细设计
    ├── 02_api/                   # ✅ P0 - 接口契约
    │   ├── data-loader-api.md    # ✅
    │   ├── strategy-base-api.md  # ✅
    │   ├── backtest-api.md       # ✅
    │   └── signal-schema.md      # ✅
    ├── 03_data/
    │   ├── DATA_DICTIONARY.md    # ✅ P0
    │   ├── DATA_QUALITY_RULES.md # ✅ P0
    │   ├── SCHEMAS/              # ✅ P0（README + 子 schema 待数据底座阶段补）
    │   │   └── README.md         # ✅
    │   └── DATA_LINEAGE.md       # ⬜ P1
    ├── 04_domain/                # ✅ P0 - A股领域知识 ⭐
    │   ├── MARKET_RULES.md       # ✅
    │   ├── FACTOR_BOOK.md        # ✅
    │   ├── STRATEGY_BOOK.md      # ✅
    │   └── GLOSSARY.md           # ⬜ P1
    ├── 05_dev/                   # ✅ P0 - 开发规范
    │   ├── CODING_STYLE.md       # ✅
    │   ├── GIT_WORKFLOW.md       # ✅
    │   ├── PROJECT_STRUCTURE.md  # ✅
    │   ├── DEPENDENCY_POLICY.md  # ⬜ P1
    │   └── TYPE_HINT_POLICY.md   # ⬜ P1
    ├── 06_test/                  # ✅ P0
    │   ├── TEST_STRATEGY.md      # ✅
    │   ├── BACKTEST_VALIDATION.md # ✅ ⭐
    │   └── TEST_DATA_FIXTURES.md # ⬜ P1
    ├── 07_ops/
    │   ├── CONFIG_REFERENCE.md   # ✅ P0
    │   ├── DEPLOYMENT.md         # ⬜ P1
    │   ├── BACKUP_RECOVERY.md    # ⬜ P1
    │   ├── TROUBLESHOOTING.md    # ⬜ P1
    │   └── OBSERVABILITY.md      # ⬜ P2
    ├── 08_user/
    │   ├── QUICKSTART.md         # ⬜ P1
    │   ├── CLI_GUIDE.md          # ⬜ P1
    │   ├── DASHBOARD_GUIDE.md    # ⬜ P1
    │   └── FAQ.md                # ⬜ P2
    └── 09_process/
        ├── BACKTEST_REPORT_TEMPLATE.md     # ✅ P0 ⭐
        ├── INVESTMENT_JOURNAL_TEMPLATE.md  # ✅ P0 ⭐
        ├── journal/                        # ⬜ 周/月度复盘日志（持续产出）
        ├── lessons.md                      # ⬜ 教训库（持续）
        └── POST_MORTEM_TEMPLATE.md         # ⬜ P2
```

**P0 完成度**：✅ 全部 14 大类约 22 份文档已落位（v1.0 设计稿）。后续随代码实现细化。

⭐ 标注的是 A股投资场景特有的关键文档，单纯通用项目模板里没有。

---

## 2. 必须有（P0）— 开发开始前/开始时

### 2.1 ADR（架构决策记录）`docs/01_architecture/adr/`

**目的**：固化关键设计决策的"为什么"，避免半年后自己问"当初我为啥选这个"。

**模板（4 段式）**：
- **背景**：当时面临什么问题、约束是什么
- **选项**：考虑过哪些方案，各自优劣
- **决定**：最终选了哪个、关键理由
- **后果**：这个决定带来的好处与代价、什么时候应该重新评估

**至少要有的几条 ADR**：
- 0001 选择 DuckDB+Parquet 而非 SQLite/PostgreSQL
- 0002 回测主框架选 vectorbt
- 0003 数据源以 AKShare 为主、Tushare 为备
- 0004 因子统一沉淀为截面宽表（而非按需计算）
- 0005 单机部署、不引入容器编排

**产出时机**：每做一个不可轻易回退的技术决策时，立刻写一条。

---

### 2.2 数据字典 `docs/03_data/DATA_DICTIONARY.md` ⭐

**目的**：消除"这个字段到底是什么意思"的歧义。A股数据来源杂、口径不一，没有数据字典就是定时炸弹。

**关键内容**：每个字段一行，列出：
- 字段名、数据类型、单位
- 业务含义（一句中文）
- 来源（AKShare 哪个接口）
- 口径说明（前复权/后复权/不复权？元/万元/亿元？）
- 空值含义（NaN 表示停牌还是数据缺失？）
- 示例值

**A股专用的关键字段必须有定义**：复权类型、是否 ST、是否停牌、流通股本 vs 总股本、TTM vs 静态 vs 动态市盈率。

---

### 2.3 数据校验规则 `docs/03_data/DATA_QUALITY_RULES.md`

**目的**：定义"什么样的数据是脏数据"，让 Validator 模块有依据。

**关键内容**：
- 硬规则（违反则拒收）：OHLCV 非空、价格 > 0、High≥Low、Volume≥0
- 软规则（违反则告警）：日涨跌幅 > 11%（疑似复权错误）、成交量为 0 但有价格变动、财务数据日环比变化 > 50%
- 跨日一致性：今日开盘价应等于昨日收盘价 ± 正常区间

---

### 2.4 A股市场规则速查 `docs/04_domain/MARKET_RULES.md` ⭐

**目的**：把所有"代码必须正面应对的 A股特殊规则"集中一处，作为开发时的检查清单。

**关键内容**：
- 交易时间、交易日历、节假日
- T+1 规则（含科创板、北交所差异）
- 涨跌停规则（主板 10%、创业板/科创板 20%、北交所 30%、ST 5%、新股首日规则）
- ST/退市风险警示规则
- 停复牌、新股上市、退市流程
- 分红送转的复权处理
- 印花税（卖出 0.05%）、过户费、券商佣金（最低 5 元）
- 龙虎榜上榜规则
- 北向资金披露规则
- 停板封单、一字板的撮合特性

---

### 2.5 因子说明书 `docs/04_domain/FACTOR_BOOK.md` ⭐

**目的**：每个因子是什么、怎么算、为什么有效、怎么解读。这是策略可解释性的基石。

**每个因子一节，模板**：
- 名称（与代码字段名一致）、类别（技术/基本面/资金/舆情）
- 公式（含变量定义）
- 经济含义（一句话解释为什么有效）
- 适用场景（适合趋势/震荡/什么市场环境）
- 局限与失效情境
- 参数默认值与可调范围
- 实现位置（指向源码）

---

### 2.6 策略说明书 `docs/04_domain/STRATEGY_BOOK.md` ⭐

**目的**：每个策略是什么、什么场景用、历史表现如何。开盘前自己心里有底，事后复盘有依据。

**每个策略一节，模板**：
- 策略名称、类型（趋势/反转/动量/轮动）
- 入场条件（用因子表达）
- 出场条件（含止盈、止损、时间止损）
- 仓位规则
- 适用市场环境（牛市/熊市/震荡）
- 历史回测概览（年化、最大回撤、夏普、胜率、链接到完整报告）
- 已知失效场景（如 2015 股灾期间策略表现）
- 风险提示

---

### 2.7 接口契约文档 `docs/02_api/`

**目的**：模块边界即合约。改实现不改接口的前提是接口先定义清楚。

**最关键的四份**：
- `data-loader-api.md`：L2 对外暴露的 `loader.get_kline / get_factors / query` 等方法签名、参数、返回 schema
- `strategy-base-api.md`：`Strategy` 基类的 `generate_signals / describe / config_schema` 接口契约
- `backtest-api.md`：`run_backtest` 的入参、出参、`BacktestResult` 结构
- `signal-schema.md`：`SignalSet` 的字段定义与示例 JSON

---

### 2.8 代码与目录规范 `docs/05_dev/`

**目的**：单人项目也要规范。否则三个月后回来看自己的代码会怀疑人生。

**必备三份**：
- `CODING_STYLE.md`：用 ruff + black + mypy 统一风格；命名约定（私有函数下划线开头、常量大写）；docstring 用 Google 风格；禁止 print 改用 loguru
- `GIT_WORKFLOW.md`：分支策略（main / dev / feature/*）、commit message 用 Conventional Commits、tag 规范
- `PROJECT_STRUCTURE.md`：每种文件该放在哪个目录、新增模块的命名与放置规则

---

### 2.9 测试策略 `docs/06_test/TEST_STRATEGY.md`

**目的**：定义"什么必须测、怎么测、覆盖率底线"。

**关键内容**：
- 单元测试覆盖：所有指标计算、所有因子计算、loader 接口、策略基类
- 集成测试覆盖：数据更新流水线、回测端到端、信号生成端到端
- 回归测试：金标准数据集（少量股票 + 已知正确结果），任何修改后必跑
- 覆盖率底线：核心模块 ≥ 80%
- 性能基准测试：回测耗时、查询延迟，超出阈值告警

---

### 2.10 回测验证清单 `docs/06_test/BACKTEST_VALIDATION.md` ⭐

**目的**：A股回测最容易"虚高"，需要一份硬性检查清单确保结果可信。

**必查项**：
- ☐ 是否使用前复权数据
- ☐ 是否考虑 T+1
- ☐ 是否处理涨跌停拒单
- ☐ 是否计入印花税（卖出 0.05%）、佣金（万 2.5、最低 5 元）
- ☐ 是否计入滑点（默认买卖各 0.1%）
- ☐ 是否过滤了 ST、停牌、上市不足 60 天
- ☐ 是否检查未来函数（因子是否只用 t-1 及之前数据）
- ☐ 是否做了走出样本测试（in-sample 调参，out-of-sample 验证）
- ☐ 是否做了参数敏感性分析（小幅调参后表现是否稳定）
- ☐ 是否与基准（沪深300）对比

---

### 2.11 配置项详表 `docs/07_ops/CONFIG_REFERENCE.md`

**目的**：所有 yaml 配置项的字典。无歧义、可复制。

**结构**：每个配置项一行：路径（如 `strategies.trend_ma.short_window`）、类型、默认值、取值范围、说明、示例。

---

### 2.12 README + CHANGELOG `docs/08_user/README.md` + `docs/09_process/CHANGELOG.md`

**README 必备**：项目一句话介绍、核心功能、技术栈、快速开始、文档地图、声明（"非投资建议"）。

**CHANGELOG**：用 Keep a Changelog 格式，记录 Added/Changed/Deprecated/Removed/Fixed/Security。每次发布更新。

---

### 2.13 回测报告模板 `docs/09_process/BACKTEST_REPORT_TEMPLATE.md` ⭐

**目的**：每次跑完回测都按统一模板出报告，便于横向对比。

**模板内容**：
- 元信息（策略、参数、股票池、时间窗口、回测日期）
- 净值曲线 + 与基准对比
- 关键指标表（年化、最大回撤、夏普、卡玛、胜率、盈亏比、换手率）
- 月度收益热力图
- 回撤分析（最大回撤起止时间、持续天数、恢复时间）
- 交易明细统计（笔数、平均持仓天数、最赚/最亏的 10 笔）
- 风险敞口（行业分布、市值分布）
- 走出样本对比
- 验证清单勾选结果（参考 BACKTEST_VALIDATION）
- 结论与下一步

---

### 2.14 投资复盘模板 `docs/09_process/INVESTMENT_JOURNAL_TEMPLATE.md` ⭐

**目的**：系统是参考，决策权在自己。复盘日志是从经验中学习的唯一通道。

**每周/每月一篇，模板**：
- 本期信号统计：触发了多少次、自己采纳了多少次
- 采纳的交易：盈亏、原因复盘（"对了为什么对、错了为什么错"）
- 未采纳的信号：事后看是对是错、当时为什么没采纳
- 系统问题：哪些信号事后看是噪声、哪些是真信号被过滤
- 改进项：策略调整、风控调整、心理调整

---

## 3. 应该有（P1）— v1.0 发布前补齐

### 3.1 模块详细设计 `docs/01_architecture/module-design/`

每个核心模块（data-layer、indicators、strategies、backtest、screener、risk）一份。包括内部结构、关键算法、依赖关系、扩展点。当模块复杂到一份接口文档说不清时就需要。

### 3.2 数据血缘 `docs/03_data/DATA_LINEAGE.md`

画出"AKShare → raw → processed → factors → signals"的完整数据流图。任意字段往上追溯能回答"这个数据从哪儿来、经过了什么处理"。

### 3.3 路线图 `docs/00_overview/ROADMAP.md`

v1.0 / v1.5 / v2.0 各自的功能范围、预计时间、依赖。给自己设节奏，避免无止境优化。

### 3.4 部署手册 `docs/07_ops/DEPLOYMENT.md`

环境要求、安装步骤、初始化流程、cron 配置示例、Dashboard 常驻方法。新机器照着做能在 30 分钟内跑起来。

### 3.5 故障排查手册 `docs/07_ops/TROUBLESHOOTING.md`

常见错误的症状、原因、修复步骤。例如"AKShare 抓取超时怎么办"、"因子重算结果异常怎么定位"。出现一次记录一次，是用经验喂出来的。

### 3.6 备份与恢复 `docs/07_ops/BACKUP_RECOVERY.md`

哪些数据需要备份、备份频率、恢复流程演练。建议每月做一次"假装数据全丢了"的恢复演练。

### 3.7 CLI / Dashboard 使用指南

CLI 每个命令的语法、参数、示例输出。Dashboard 每个页面能做什么、操作流程、典型用法。

### 3.8 测试数据 fixtures `docs/06_test/TEST_DATA_FIXTURES.md`

测试用的"金标准数据集"是怎么准备的（如选了 5 只代表性股票 + 1 年数据）、放在哪、怎么更新。

### 3.9 类型注解与依赖政策

`TYPE_HINT_POLICY.md`：哪些函数必须有类型注解（公开 API 必须，内部辅助可选）、mypy 严格度设置。

`DEPENDENCY_POLICY.md`：新增依赖前的检查清单（活跃度、license、安全记录），禁用清单。

### 3.10 术语表 `docs/04_domain/GLOSSARY.md`

A股 + 量化领域所有缩写与术语的统一定义。新人（或半年后的自己）查一下就懂。

---

## 4. 可选（P2）— 规模或场景需要时再做

| 文档 | 触发条件 |
|---|---|
| `OBSERVABILITY.md` | 引入 Prometheus/Grafana 等监控时 |
| `FAQ.md` | 用户/朋友开始问相同问题时 |
| `POST_MORTEM_TEMPLATE.md` | 出现一次重大事故后立刻建立 |
| `SECURITY.md` | 接入实盘 API 后必须 |
| `CONTRIBUTING.md` | 项目开源或多人协作时 |
| `LICENSE` | 项目公开发布时 |

---

## 5. 文档产出顺序建议

按"先解锁开发→再支撑质量→最后服务运行"的顺序：

**第一批（动手前 1 天）**：项目结构 + Git 工作流 + 代码规范 + 第一批 ADR + README 骨架

**第二批（数据底座阶段同步产出）**：数据字典 + 数据校验规则 + A股市场规则速查 + 配置项详表

**第三批（策略与回测阶段同步产出）**：因子说明书 + 策略说明书 + 接口契约 + 测试策略 + 回测验证清单 + 回测报告模板

**第四批（v1.0 发布前补齐）**：模块详细设计 + 部署手册 + 备份恢复 + CLI/Dashboard 指南 + 路线图

**持续更新**：CHANGELOG、ADR、TROUBLESHOOTING、INVESTMENT_JOURNAL（投资复盘）

---

## 6. 文档维护原则

**就近原则**：代码改了，配套文档同一个 PR 改完。不允许"文档稍后补"。

**单一信息源**：同一个事实只在一个地方记录，其他地方引用。例如复权规则只在 `MARKET_RULES.md` 里写一次，其他文档引用。

**可执行优于描述**：能用代码示例的不用纯文字、能用配置示例的不用规则描述。读者最快能复制粘贴跑起来。

**新人视角检验**：每写完一份文档问自己——三个月后看自己的代码、半年后接手项目的人，能否仅凭这份文档完成工作？不能则补。

**A股领域文档不可省**：通用项目模板里没有 `MARKET_RULES.md` / `FACTOR_BOOK.md` / `STRATEGY_BOOK.md`，但这个项目里它们是核心资产，比代码更有长期价值。

---

> 本文档与项目共同演进。任何新增文档需在第 1 节"全景图"中登记。
