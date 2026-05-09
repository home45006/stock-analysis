# 配置项详表

> 所有 yaml 配置项的字典：路径、类型、默认值、取值范围、说明、示例。无歧义、可复制。

---

## 配置加载

所有配置由 `src/settings.py` 用 pydantic-settings 加载，遵循优先级：

```
环境变量（最高） > config/secrets.yaml > config/settings.yaml > 代码默认值
```

环境变量命名：`STOCK_<嵌套路径大写>`，如 `STOCK_DATA__ROOT_PATH=/data/stock`。

---

## config/settings.yaml — 全局配置

```yaml
# === 路径配置 ===
data:
  root_path: "./data"               # 数据根目录
  raw_subpath: "raw"
  processed_subpath: "processed"
  cache_subpath: "cache"
  audit_subpath: "audit"
  quarantine_subpath: "quarantine"

# === DuckDB 配置 ===
duckdb:
  database_path: ":memory:"         # 默认内存模式，按需切到文件 "./data/main.duckdb"
  threads: 4                        # 并发线程数
  memory_limit: "4GB"

# === 数据获取 ===
fetcher:
  rate_limit_per_sec: 5             # AKShare 每秒请求上限
  retry_max: 3                      # 失败最大重试次数
  retry_backoff: 2.0                # 退避因子
  timeout: 30                       # 单次请求超时（秒）
  batch_size: 100                   # 批量抓取的批大小

# === 时区与日历 ===
locale:
  timezone: "Asia/Shanghai"
  market: "A_SHARE"

# === 日志 ===
logging:
  level: "INFO"                     # DEBUG / INFO / WARNING / ERROR
  rotation: "1 day"
  retention: "30 days"
  format: "json"                    # json / text

# === 调度 ===
scheduler:
  daily_update_time: "17:00"        # 每日数据更新时间
  signal_generation_time: "17:30"   # 信号生成时间

# === 通知 ===
notify:
  enabled: true
  channels: ["email"]               # email / dingtalk
  on_signal: true                   # 收盘信号生成完成时推送
  on_error: true                    # 任何 ERROR 级日志触发推送

# === 资金与风控（默认值，可被策略级覆盖）===
risk:
  capital_total: 1000000            # 模拟资金（元）
  max_positions: 10                 # 最多同时持仓数
  max_single_weight: 0.10           # 单只持仓上限
  max_industry_weight: 0.30         # 单行业持仓上限
  max_drawdown_stop: 0.20           # 最大回撤熔断
  liquidity_min_amount: 50000000    # 最低日均成交额（元，5000 万）

# === 回测默认 ===
backtest:
  fee_rate: 0.00025                 # 佣金率
  fee_min: 5.0                      # 单笔最低佣金
  stamp_duty: 0.0005                # 印花税（卖出 0.05%）
  slippage: 0.001                   # 滑点（买卖各 0.1%）
  benchmark: "000300.SH"
  enforce_t_plus_1: true
  enforce_price_limit: true
  enforce_suspension: true
  exclude_st: true
  exclude_new_listing_days: 60
```

---

## config/secrets.yaml — 凭证（不入 git）

模板文件 `config/secrets.example.yaml`：

```yaml
notify:
  email:
    smtp_host: "smtp.qq.com"
    smtp_port: 465
    username: "your@qq.com"
    password: "授权码"
    from_addr: "your@qq.com"
    to_addrs: ["your@qq.com"]
  dingtalk:
    webhook_url: "https://oapi.dingtalk.com/robot/send?access_token=..."
    secret: "SEC..."

# 备用数据源
tushare:
  token: "..."
```

---

## config/strategies/{name}.yaml — 策略配置

每个策略一份。结构与策略类的 `config_schema()` 严格对应。

`trend_ma.yaml` 示例：

```yaml
short_window: 5
long_window: 20
vol_filter: 1.5
stop_loss: 0.08
take_profit: 0.25
max_holding_days: 30
universe: "all"                   # all / csi300 / csi500 / 自定义代码列表
```

---

## config/strategies/weights.yaml — 融合权重

```yaml
strategies:
  trend_ma: 0.30
  macd_momentum: 0.25
  oversold_rebound: 0.20
  industry_rotation: 0.25

# 融合规则
top_n: 20                         # 输出前 N
min_strategies_voted: 1           # 至少 N 个策略看好才入选
industry_max_picks: 5             # 同行业最多保留几只
```

---

## config/watchlist.yaml — 自选股

```yaml
holdings:
  - code: "600519"
    cost: 1680.00
    shares: 100
    bought_at: "2024-08-15"
    notes: "长期持有"
  - code: "300750"
    cost: 220.50
    shares: 200
    bought_at: "2025-03-10"

watchlist:                        # 关注但不持仓
  - "000001"
  - "601318"
  - "688981"
```

---

## 配置项详表（汇总）

| 路径 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `data.root_path` | str | `./data` | 数据根目录 |
| `duckdb.database_path` | str | `:memory:` | DuckDB 路径，`:memory:` 为内存模式 |
| `duckdb.threads` | int | 4 | 查询并行度 |
| `duckdb.memory_limit` | str | `4GB` | 内存上限 |
| `fetcher.rate_limit_per_sec` | int | 5 | AKShare 限速 |
| `fetcher.retry_max` | int | 3 | 失败重试次数 |
| `fetcher.retry_backoff` | float | 2.0 | 指数退避因子 |
| `fetcher.timeout` | int | 30 | 单请求超时（秒） |
| `fetcher.batch_size` | int | 100 | 批抓批大小 |
| `locale.timezone` | str | `Asia/Shanghai` | 时区 |
| `logging.level` | enum | `INFO` | 日志级别 |
| `logging.rotation` | str | `1 day` | 日志滚动周期 |
| `logging.retention` | str | `30 days` | 日志保留 |
| `scheduler.daily_update_time` | str | `17:00` | 数据更新触发时间 |
| `scheduler.signal_generation_time` | str | `17:30` | 信号生成触发时间 |
| `notify.enabled` | bool | true | 是否启用通知 |
| `notify.channels` | list | `[email]` | 通知渠道 |
| `risk.capital_total` | float | 1000000 | 模拟资金 |
| `risk.max_positions` | int | 10 | 最多持仓数 |
| `risk.max_single_weight` | float | 0.10 | 单只仓位上限 |
| `risk.max_industry_weight` | float | 0.30 | 单行业上限 |
| `risk.max_drawdown_stop` | float | 0.20 | 回撤熔断 |
| `risk.liquidity_min_amount` | float | 5e7 | 流动性下限 |
| `backtest.fee_rate` | float | 0.00025 | 佣金率（万 2.5） |
| `backtest.fee_min` | float | 5.0 | 单笔最低佣金 |
| `backtest.stamp_duty` | float | 0.0005 | 印花税 |
| `backtest.slippage` | float | 0.001 | 滑点 |
| `backtest.benchmark` | str | `000300.SH` | 基准指数 |
| `backtest.enforce_t_plus_1` | bool | true | T+1 约束 |
| `backtest.enforce_price_limit` | bool | true | 涨跌停约束 |
| `backtest.enforce_suspension` | bool | true | 停牌约束 |
| `backtest.exclude_st` | bool | true | 剔除 ST |
| `backtest.exclude_new_listing_days` | int | 60 | 新股剔除天数 |

---

## 配置变更流程

新增配置项：

1. 在本表新增一行
2. 在对应 yaml 与 `src/settings.py` pydantic 模型中添加
3. 提供合理默认值
4. 在 CHANGELOG 标注

废弃配置项：

1. 标注 `[Deprecated]`
2. 加载时打印 warning 但不报错
3. 至少一个 minor 版本后才删除

---

## 环境变量覆盖示例

```bash
# 临时切换到生产数据目录
export STOCK_DATA__ROOT_PATH=/data/stock

# 临时调高 DuckDB 内存
export STOCK_DUCKDB__MEMORY_LIMIT=16GB

# 临时关闭通知（用于测试）
export STOCK_NOTIFY__ENABLED=false
```
