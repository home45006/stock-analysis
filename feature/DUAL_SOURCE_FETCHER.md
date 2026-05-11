# 生产级双源数据策略：Tushare 主 + AKShare 兜底

> Feature 提案 · 状态：草稿 · 作者：自动生成 · 日期：2026-05-11
> 目标读者：项目维护者，决定是否接纳本提案进入 1.x roadmap

---

## TL;DR

把 `src/data/fetcher.py` 的默认数据源从单一 AKShare 升级为 **Tushare Pro 主源 + AKShare 兜底** 的双源架构。新增 `TushareFetcher`（与现有 `AKShareFetcher` 同形）和 `FallbackFetcher`（包装两个具体 fetcher，主源失败时透明切换）。配置层通过 `STOCK_DATA__SOURCE_STRATEGY` 切换：`akshare` / `tushare` / `fallback`，**默认仍为 `akshare`**，允许用户按需启用。

代码改动量约 **400 行新增 + 30 行修改**，对现有调用方零侵入（`default_fetcher()` 单一切换点）。

---

## 1. 现状与动机

### 1.1 现状

`src/data/fetcher.py` 已具备良好抽象：
- `Fetcher` 抽象基类定义 6 个抓取方法
- `TokenBucket` 限速、`retry_with_backoff` 重试与数据源解耦
- `AKShareFetcher` 是当前唯一实现
- `default_fetcher()` 是上层（`updater.py`、CLI）的唯一入口

源码注释已显式预留 Tushare 接入位（`fetcher.py:10`）。

### 1.2 痛点

AKShare 作为社区维护的爬虫聚合库，用于个人研究合格，但承担"日更生产 → 信号 → 推送"链路的稳定性不够：

| 维度 | 实际表现 | 风险等级 |
|---|---|---|
| 接口稳定性 | 中文列名/字段经常变（如 `成交额` ↔ `成交金额`） | **高** |
| 限频策略 | 无 SLA，被东财/新浪封 IP 后整链路停摆 | **高** |
| 财务数据 | 接口分散在 10+ 个函数，字段含义不一致 | 中 |
| 北向资金/龙虎榜 | 频繁 502，需大量 retry | 中 |
| 历史数据回溯 | 部分接口只返回近 N 期，无法精确控制 start/end | 中 |
| 行情质量 | 复权计算偶有差异（社区多次反馈） | 中 |

### 1.3 为什么选 Tushare Pro 作为主源

- **接口稳定 5+ 年**，字段命名规范（英文 + 文档清晰）
- **限频明确**：按积分/会员等级，可预算可监控
- **覆盖全面**：日线、分钟、财报、北向、龙虎榜、指数、ETF 一站搞定
- **价格可控**：200 元/年（5000 积分）覆盖个人量化全部场景
- **官方 SDK** `tushare`，pip 直装，依赖少

但 Tushare 也有短板：
- 部分另类数据（如雪球热度、概念板块）AKShare 更全
- 偶发的服务端维护窗口
- token 配额耗尽场景需兜底

→ **结论**：双源策略而非完全替换。

---

## 2. 目标 / 非目标

### 2.1 目标

- ✅ 引入 `TushareFetcher`，与 `AKShareFetcher` 接口完全等价
- ✅ 引入 `FallbackFetcher`，主源失败/超限时透明切换备源，**调用方无感知**
- ✅ 配置驱动，单一开关切换三种模式
- ✅ 字段口径对齐（详见 §5.2），保证下游 schema 不变
- ✅ 失败/降级事件全部进入 `data/audit/`，可被监控告警捕获
- ✅ 既有测试全部继续通过；新增 fetcher 各自有 unit + integration 测试

### 2.2 非目标

- ❌ 不替换 AKShare（仍作为兜底保留）
- ❌ 不引入 Wind / iFinD 等付费机构源（成本/合规问题，单独决策）
- ❌ 不重构 `Fetcher` 抽象基类（已经够用）
- ❌ 不实现实时行情/分钟级数据（本期仅日线/财务/北向/龙虎榜，与现状对齐）
- ❌ 不做跨源数据 diff 校验（独立 feature，见 §11 后续工作）

---

## 3. 总体方案

```
┌──────────────────────────────────────────────┐
│   上层调用方（updater / CLI / strategies）   │
└──────────────────────┬───────────────────────┘
                       │ default_fetcher()
                       ▼
┌──────────────────────────────────────────────┐
│   工厂：依据 settings.fetcher.source_strategy │
└────┬───────────────┬───────────────┬─────────┘
     │ akshare       │ tushare       │ fallback
     ▼               ▼               ▼
┌──────────┐   ┌──────────┐   ┌─────────────────┐
│ AKShare  │   │ Tushare  │   │ FallbackFetcher │
│ Fetcher  │   │ Fetcher  │   ├─────────────────┤
└──────────┘   └──────────┘   │ primary: TS     │
                              │ backup:  AK     │
                              └─────────────────┘
```

三种模式的语义：

| 模式 | 行为 |
|---|---|
| `akshare`（默认） | 当前行为，零变更 |
| `tushare` | 仅用 Tushare，无兜底，要求高 SLA 场景 |
| `fallback` | Tushare 主，单方法失败/限频/超时后用 AKShare 重试一次 |

---

## 4. 关键设计决策

| 决策 | 选项 | 选择 | 理由 |
|---|---|---|---|
| 兜底粒度 | a) 整个 Fetcher 失败才切 b) 每个方法独立切 | **(b)** | 主源单接口异常不影响其他接口，最大化主源使用率 |
| 兜底是否重试主源 | a) 直接转备源 b) 主源 retry 用尽再转 | **(b)** | 复用既有 retry 机制，避免误降级 |
| 字段对齐时机 | a) 在 Fetcher 内部归一化 b) 在 storage 层 | **(a)** | 保证 Fetcher 接口契约对所有源完全一致 |
| token 管理 | a) 配置文件 b) 环境变量 c) secrets.yaml | **(c)+(b)** | secrets.yaml 已是项目密钥惯例，env 覆盖优先 |
| 降级是否告警 | a) 静默 b) 每次告警 c) 累计阈值告警 | **(c)** | 偶发降级正常，1 小时内 ≥ 5 次说明主源异常 |
| 数据差异处理 | a) 记录但不报警 b) 强校验阻断 | **(a)** | 双源字段口径有先天差异，硬阻断会经常误杀 |

---

## 5. 详细设计

### 5.1 `TushareFetcher` 实现要点

新增 `src/data/fetchers/tushare.py`（拆子目录：见 §5.6）：

```python
class TushareFetcher(Fetcher):
    """Tushare Pro 数据源。

    需要 token（pro.tushare.pro 注册后获取）。
    通过 settings.fetcher.tushare_token 或环境变量 STOCK_FETCHER__TUSHARE_TOKEN 注入。
    """

    def __init__(self, *, config: FetcherConfig | None = None,
                 token: str | None = None) -> None:
        super().__init__(config=config)
        try:
            import tushare as ts
        except ImportError as exc:
            raise FetcherError("tushare 未安装；运行 `uv add tushare`") from exc
        # 凭证来源（优先级从高到低）：
        #   1. 显式构造参数 token=...（测试用）
        #   2. 环境变量 STOCK_TUSHARE__TOKEN（CI/CD 友好）
        #   3. config/secrets.yaml 中的 tushare.token（开发主用）
        token = token or get_settings().tushare.token
        if not token:
            raise FetcherError(
                "Tushare token 缺失；在 config/secrets.yaml 配置 tushare.token "
                "或设置环境变量 STOCK_TUSHARE__TOKEN"
            )
        ts.set_token(token)
        self._pro = ts.pro_api()

    def fetch_kline_daily(self, code, start, end, *, adjust="qfq"):
        ts_code = _to_tushare_code(code)            # 600000 → 600000.SH
        # 复权：tushare pro_bar 接口同时返回前/后/不复权
        adj = {"qfq": "qfq", "hfq": "hfq", "none": None}[adjust]
        def _do():
            import tushare as ts
            return ts.pro_bar(
                ts_code=ts_code, adj=adj, freq="D",
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
            )
        df = self._call(f"ts_kline[{code}]", _do)
        return _normalize_tushare_kline(df, code)

    # 其余 5 个方法对应：
    # stock_basic       → pro.stock_basic(exchange='', list_status='L')
    # calendar          → pro.trade_cal(exchange='SSE', start_date=..., end_date=...)
    # financial_report  → pro.fina_indicator(ts_code=...)
    # north_money       → pro.moneyflow_hsgt(start_date=..., end_date=...)
    # dragon_tiger      → pro.top_list(trade_date=...)（按日历循环聚合）
```

**关键差异点处理**：
- 股票代码：项目内部用 `600000`（6 位），Tushare 用 `600000.SH`/`000001.SZ`，统一在 fetcher 边界转换
- 日期格式：项目内部 `datetime.date`，Tushare `YYYYMMDD` 字符串
- 复权：`pro_bar` 是封装函数，不在 `pro_api` 上，注意 import 路径
- 限频：Tushare 是按分钟限频（不同接口不同），需要给 `TokenBucket` 加按方法的 QPS 配置

### 5.2 字段映射对齐表

下游 schema（详见 `docs/03_data/SCHEMAS/`）必须保持不变。每个抓取方法的源 → 目标映射：

#### kline_daily

| 项目目标字段 | AKShare 源字段 | Tushare 源字段 | 转换说明 |
|---|---|---|---|
| `date` | `日期`（str） | `trade_date`（str YYYYMMDD） | 都转 `datetime.date` |
| `code` | `股票代码` | `ts_code` | TS 去掉 `.SH/.SZ` 后缀 |
| `open` | `开盘` | `open` | 直接映射 |
| `high` | `最高` | `high` | 直接映射 |
| `low` | `最低` | `low` | 直接映射 |
| `close` | `收盘` | `close` | 直接映射 |
| `volume` | `成交量`（手） | `vol`（手） | 单位一致，转 int64 |
| `amount` | `成交额`（元） | `amount`（千元）| **TS 需 × 1000 转元** |
| `turnover` | `换手率`（%） | `turnover_rate`（%） | 都 ÷ 100 转小数 |
| `pct_change` | `涨跌幅`（%） | `pct_chg`（%） | 都 ÷ 100 转小数 |

#### stock_basic

| 目标 | AKShare | Tushare |
|---|---|---|
| `code` | `code` | `symbol`（去后缀） |
| `name` | `name` | `name` |

> Tushare 还能多带 `industry`、`area`、`list_date`，本期不消费但保留在 raw 层。

#### trade_calendar

| 目标 | AKShare | Tushare |
|---|---|---|
| `date` | `trade_date` | `cal_date` |
| `is_open` | 默认 1（AK 只返开市日） | `is_open`（0/1 都返） |

> **重要差异**：AKShare 只返回开市日（默认填 `is_open=1`），Tushare 同时返回开市/休市日。统一规则：**只保留 `is_open=1` 的行**，下游使用方式不变。

#### financial_report

字段差异最大，设计原则：**两个源都先入 raw，processed 层基于 Tushare 字段为准建模**。AKShare 财务数据仅用于个别 Tushare 缺失场景的兜底。详细映射拆到独立 PR。

#### north_money

| 目标 | AKShare | Tushare |
|---|---|---|
| `date` | `日期` | `trade_date` |
| `north_buy` | `买入成交额`（亿元） | `north_money`（百万元） | **单位换算** |
| `north_sell` | `卖出成交额`（亿元） | （需用 hk_hold + 推算） | 暂以 AK 为准 |
| `north_net` | `成交净买额`（亿元） | `north_money`（百万元，已是净） | 单位 + 含义对齐 |

> **本接口建议 fallback 时优先 AK**——Tushare 北向接口字段较抽象，AK 的口径更贴合 A 股投资者常用语义。

#### dragon_tiger

字段较多，原则：保留 raw 异构，processed 层只标准化 5 个核心字段（`date / code / name / net_buy / reason`）。

### 5.3 `FallbackFetcher` 容灾包装

新增 `src/data/fetchers/fallback.py`：

```python
class FallbackFetcher(Fetcher):
    """主源 + 备源的双源 Fetcher。

    每个抓取方法独立判定降级；主源耗尽 retry 后单次调用备源。
    所有降级事件写入 audit 日志，便于监控。
    """

    def __init__(self, primary: Fetcher, backup: Fetcher,
                 *, config: FetcherConfig | None = None) -> None:
        super().__init__(config=config)
        self._primary = primary
        self._backup = backup
        self._stats = FallbackStats()  # 内存计数器；可选 Prometheus 暴露

    def _call_with_fallback(self, method_name: str, *args, **kwargs) -> pd.DataFrame:
        try:
            df = getattr(self._primary, method_name)(*args, **kwargs)
            self._stats.record_success(method_name, source="primary")
            return df
        except (FetcherError, FetcherRateLimitError) as exc:
            logger.warning("primary {} failed: {}; falling back", method_name, exc)
            self._stats.record_fallback(method_name, reason=str(exc))
            _audit_fallback_event(method_name, exc)  # 写 data/audit/fallback_events.jsonl
            try:
                df = getattr(self._backup, method_name)(*args, **kwargs)
                self._stats.record_success(method_name, source="backup")
                return df
            except Exception as exc2:
                self._stats.record_total_failure(method_name)
                raise FetcherError(
                    f"both primary and backup failed for {method_name}: "
                    f"primary={exc}, backup={exc2}"
                ) from exc2

    # 6 个方法都是一行委托：
    def fetch_kline_daily(self, code, start, end, *, adjust="qfq"):
        return self._call_with_fallback("fetch_kline_daily", code, start, end, adjust=adjust)
    # ... 其余 5 个同形
```

**降级触发条件**（在 `_call_with_fallback` 内判断）：
- `FetcherRateLimitError`：立即降级（不再 retry）
- `FetcherError`（重试已耗尽）：降级
- `requests.Timeout`/网络异常（被包成 FetcherError）：降级
- 数据合法但为空 DataFrame：**不降级**（认为业务上确实无数据）

**降级累计告警**：
- 1 小时内 ≥ 5 次降级 → 触发 WARNING 告警（走 `notify` 模块）
- 单次方法连续 3 次降级 → 触发 ERROR 告警（怀疑主源接口下线）

### 5.4 配置变更

**设计原则**：把 Tushare **凭证**（token）和 Tushare **行为参数**（限频等）分开放：
- `tushare.token` 在顶层（与既有 `config/secrets.example.yaml` 约定保持一致），方便未来非 fetcher 场景复用
- `fetcher.*` 仍然只放 fetcher 通用 + 双源策略相关参数

`src/settings.py` 改动：

```python
class FetcherConfig(BaseModel):
    rate_limit_per_sec: float = Field(default=5.0, gt=0)
    retry_max: int = Field(default=3, ge=0)
    retry_backoff: float = Field(default=2.0, ge=1.0)
    timeout: int = Field(default=30, ge=1)
    batch_size: int = Field(default=100, ge=1)

    # 新增 ↓
    source_strategy: Literal["akshare", "tushare", "fallback"] = "akshare"
    tushare_rate_limit_per_min: int = 500         # 按会员等级配
    fallback_alert_threshold_per_hour: int = 5


class TushareConfig(BaseModel):
    """Tushare 凭证。

    放顶层（而非嵌在 FetcherConfig 内）的原因：
    - 与既有 config/secrets.example.yaml 的 tushare.token 约定保持一致
    - 未来如果有非 fetcher 用途（独立财务客户端、指数组件等），可复用同一凭证
    """
    token: str | None = None


class Settings(BaseSettings):
    ...
    fetcher: FetcherConfig = Field(default_factory=FetcherConfig)
    tushare: TushareConfig = Field(default_factory=TushareConfig)  # 新增
    ...
```

`config/settings.yaml` 增加：
```yaml
fetcher:
  source_strategy: akshare    # akshare | tushare | fallback
  tushare_rate_limit_per_min: 500
  fallback_alert_threshold_per_hour: 5
```

`config/secrets.yaml`（已在 .gitignore；模板见 `secrets.example.yaml`）：
```yaml
tushare:
  token: "your_token_here"   # 从 https://tushare.pro/user/token 获取
```

环境变量优先级最高（CI/CD 友好）：
- `STOCK_FETCHER__SOURCE_STRATEGY=fallback`
- `STOCK_TUSHARE__TOKEN=xxx`

**安全提示**：禁止把 token 通过 chat、PR description、issue 评论等渠道传输。本机注入路径：
1. 推荐：人工编辑 `config/secrets.yaml`
2. CI：通过 secret manager 注入 `STOCK_TUSHARE__TOKEN` 环境变量
3. 一旦 token 出现在不该出现的地方（聊天历史、git log、日志文件），**立即去 tushare.pro 重置**——重置即时生效，旧 token 立刻失效。

### 5.5 工厂改造

`src/data/fetcher.py` 中：

```python
def default_fetcher() -> Fetcher:
    """返回项目默认数据源，由 settings.fetcher.source_strategy 决定。"""
    strategy = get_settings().fetcher.source_strategy
    if strategy == "akshare":
        return AKShareFetcher()
    if strategy == "tushare":
        return TushareFetcher()
    if strategy == "fallback":
        return FallbackFetcher(
            primary=TushareFetcher(),
            backup=AKShareFetcher(),
        )
    raise ConfigError(f"unknown source_strategy: {strategy}")
```

上层调用方（`updater.py` / `cli.py`）**零改动**。

### 5.6 文件组织建议

当前 `src/data/fetcher.py` 单文件 346 行，加上 Tushare + Fallback 会膨胀到 ~700 行。建议拆：

```
src/data/
├── fetcher.py              # 保留：Fetcher 基类 + TokenBucket + retry + factory
├── fetchers/               # 新增：具体实现各占一文件
│   ├── __init__.py
│   ├── akshare.py          # 从 fetcher.py 迁出 AKShareFetcher
│   ├── tushare.py          # 新增
│   └── fallback.py         # 新增
└── ...
```

`fetcher.py` 顶部 re-export 关键符号，保持外部 import 路径不变（`from src.data.fetcher import AKShareFetcher`）。

---

## 6. 数据一致性策略

双源最大的隐患不是"切不切得过去"，而是"两个源的同一字段口径细微不一致，导致下游因子/信号在主备切换前后悄悄改变"。

### 6.1 核心策略

1. **Schema 在 Fetcher 边界统一**：每个 `_normalize_*` 函数输出严格相同的列名、单位、dtype
2. **复权语义对齐**：项目默认 `qfq`（前复权），两个源都用前复权，**且复权基准时间必须一致**（默认到当日）
3. **缺失值处理**：两个源都用 `pd.NA`/`np.nan`，禁止 `0` 或空字符串
4. **时区**：所有 `date` 字段都是无时区的 `datetime.date`，避免被某个源带入 UTC

### 6.2 验收做法

进入 `fallback` 模式前，必须先跑一次"对账测试"：
- 选 100 只代表性股票（沪深各半，含 ST/科创/创业）
- 抓最近 60 个交易日的日线
- 两个源各跑一次，diff 各字段
- **OHLC 不允许差异**；`volume`/`amount` 容差 < 0.1%（成交单位换算误差）；`pct_change` 容差 < 0.5%（复权基准差）
- 全部通过才能上 `fallback`

对账脚本放 `scripts/verify_dual_source.py`，跑一次产出报告 `docs/03_data/DUAL_SOURCE_DIFF_REPORT.md`。

---

## 7. 实施分阶段

| 阶段 | 工作 | 工时估算 | 依赖 |
|---|---|---|---|
| P1 | 拆 `src/data/fetchers/` 子目录，迁 AKShareFetcher，所有测试通过 | 0.5d | 无 |
| P2 | 实现 `TushareFetcher`，6 个方法 + 单测 | 1.5d | P1 + Tushare token |
| P3 | 字段对齐（§5.2），写 `_normalize_tushare_*` 函数 + 边界测试 | 1d | P2 |
| P4 | 实现 `FallbackFetcher` + audit 事件 + 单测 | 0.5d | P2 |
| P5 | 配置 + 工厂改造 + 文档（README / docs/03_data） | 0.5d | P4 |
| P6 | 跑对账脚本，产出 DIFF_REPORT，决定 fallback 是否可启用 | 0.5d | P5 |
| P7 | （可选）告警接入 notify 模块，累计降级阈值告警 | 0.5d | P5 |

总计：**4-5 人日**。

每个 P 都是独立 PR，可单独 merge、单独回滚。

---

## 8. 测试方案

### 8.1 单元测试（不打网络）

- `TushareFetcher`：mock `tushare.pro_api()` 返回固定 DataFrame，验证字段映射、单位换算、错误分类
- `FallbackFetcher`：mock `primary` 抛异常，验证 `backup` 被调用、stats 被记录、audit 写入
- `_normalize_tushare_*`：黄金样本（fixture YAML），输入 → 期望输出

### 8.2 集成测试（可选打网络，标 `@pytest.mark.integration`）

- 真实 token 抓 100 只股票最近 5 日，验证不抛异常 + 字段齐
- AKShare 同样股票同样日期，diff 字段（容差见 §6.2）
- 故意用错误 token，验证 `fallback` 模式自动转 AKShare 且整体不失败

### 8.3 回归测试

- 现有 `tests/data/test_fetcher.py`、`tests/data/test_updater.py` 全部不动地通过
- `tests/regression/` 黄金主测试在 `akshare` 模式下输出哈希不变

---

## 9. 监控与可观测性

### 9.1 日志

- 主源成功：`DEBUG`
- 降级事件：`WARNING`，含方法名、错误原因、参数摘要
- 主备都失败：`ERROR`，附完整异常链

### 9.2 持久化审计

`data/audit/fallback_events.jsonl` 每行一条：
```json
{"ts": "2026-05-11T17:03:22+08:00", "method": "fetch_kline_daily",
 "code": "600519", "primary_error": "FetcherRateLimitError: ...",
 "backup_status": "ok"}
```

### 9.3 累计告警（接入 `src/notify/`）

复用既有 `NotifyConfig.on_error` 机制，新增 fallback 告警类型：
- `FALLBACK_RATE_HIGH`：1 小时内降级 ≥ 5 次
- `FALLBACK_PRIMARY_DEAD`：单方法连续 3 次降级
- `FALLBACK_BOTH_FAILED`：主备同时失败（紧急）

---

## 10. 风险与回滚

### 10.1 主要风险

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| Tushare 字段口径与 AKShare 微差导致信号回测结果变化 | 高 | 中 | §6 对账机制 + 默认仍 `akshare` |
| Token 泄漏 | 中 | 高 | secrets.yaml 已在 .gitignore；env 优先；禁止在 chat/PR/log 中传输；泄漏后立即在 tushare.pro 重置 |
| Tushare 服务端维护窗口 | 中 | 低 | fallback 模式自动接管 |
| 个人 Tushare 积分耗尽影响生产 | 中 | 中 | fallback 兜底 + 阈值告警 |
| 子目录重构破坏既有 import | 低 | 中 | `fetcher.py` 顶层 re-export 保持兼容 |
| `pro_bar` 复权基准与 AKShare 不一致 | 中 | 高 | 对账脚本强制覆盖 |

### 10.2 回滚

每阶段独立可回滚：
- 配置回滚：`source_strategy: akshare`，**秒级生效**，无需重启 schedule
- 代码回滚：每阶段一个 PR，`git revert` 即可
- 完全卸载：删 `src/data/fetchers/{tushare,fallback}.py`，配置项保持兼容（默认值即旧行为）

---

## 11. 替代方案对比

本节回答"为什么不直接用 X"。

| 方案 | 优点 | 缺点 | 是否采纳 |
|---|---|---|---|
| **A. 仅替换为 Tushare（无兜底）** | 最简单，代码量最少 | Tushare 服务端故障/积分耗尽时整链路停 | ❌ 不达"生产级"目标 |
| **B. 仅升级 AKShare retry 策略** | 零依赖、零成本 | 治标不治本，AK 的接口稳定性问题靠 retry 解决不了 | ❌ |
| **C. Tushare 主 + AKShare 备（本提案）** | 稳定 + 兜底 + 可控成本 | 字段对齐工作量、双源差异需持续维护 | ✅ |
| D. Tushare 主 + 交易所官网备 | 数据最权威 | 解析自己写、工作量爆炸 | ❌ 工作量过大 |
| E. 引入 RQData / JQData | 量化场景体验更好 | 5000+/年成本、个人项目过度 | ❌ 性价比低 |
| F. 三源（TS + AK + Wind）| 最稳 | Wind 个人版 1w+/年 | ❌ 成本不合理 |

**结论：方案 C**。

---

## 12. 决策事项（待确认）

打 ☐ 表示需要项目所有者拍板：

- ☐ 是否接受新增依赖 `tushare>=1.4`（约 1MB，纯 Python，依赖少）
- ☐ Tushare 会员等级与对应 `tushare_rate_limit_per_min` 的预算（200/500/2000+）
- ☐ 是否在 `fallback` 模式下默认开启 §9.3 告警（建议是）
- ☐ 是否同步把 financial_report 的 schema 从 AK 字段切到 TS 字段（建议下一个独立 PR 处理，避免本期变更过大）
- ☐ 文档落位：本提案是否合并入 `docs/03_data/` 永久文档（建议 P5 合并时一起做）

---

## 13. 后续工作（不在本提案范围）

- 跨源数据 diff 校验长期化：纳入 daily 调度，每日抽查 20 只股票出 diff 报告
- TushareFetcher 增加分钟线/Tick 支持（需更高会员等级）
- 接入 baostock / efinance 作为第三兜底（极低优先级）
- 把 `Fetcher` 改造为 async（如果后续要做并发抓取）

---

## 附录 A：依赖与成本

- 新增 pip 依赖：`tushare>=1.4`（无重型依赖，仅 `requests`、`pandas`）
- 新增账号：tushare.pro 注册（手机号即可）
- 推荐会员：**普通用户 200 元/年（5000 积分）**，覆盖个人量化所有接口
- token 存储：`config/secrets.yaml` 顶层 `tushare.token`（已在 `.gitignore`），与既有 `secrets.example.yaml` 模板一致

## 附录 B：相关源码位置

- 抽象基类：`src/data/fetcher.py:136`（`Fetcher`）
- 现有 AK 实现：`src/data/fetcher.py:228`（`AKShareFetcher`）
- 工厂：`src/data/fetcher.py:334`（`default_fetcher`）
- 配置：`src/settings.py:104`（`FetcherConfig`，本提案在其后新增 `TushareConfig`）
- 凭证模板：`config/secrets.example.yaml:14`（`tushare.token`）
- 上层调用：`src/data/updater.py`、`src/cli.py`
