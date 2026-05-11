# 双源数据策略：Tushare 主 + AKShare 备

> 抓取层支持三种数据源策略，由 `settings.fetcher.source_strategy` 控制。本文是**使用手册**；设计依据见 [feature/DUAL_SOURCE_FETCHER.md](../../feature/DUAL_SOURCE_FETCHER.md)。

---

## TL;DR

| 模式 | 行为 | 何时用 |
|---|---|---|
| `akshare`（默认） | 单源 AKShare，与历史行为一致 | 本地开发、CI、个人调研 |
| `tushare` | 单源 Tushare Pro | 短期验证 Tushare 质量 |
| `fallback` | Tushare 主 + AKShare 备，每方法独立判定降级 | **生产推荐** |

切换示例：

```bash
# 1. 在 config/secrets.yaml 配置 token
echo 'tushare:\n  token: "your-token"' >> config/secrets.yaml

# 2. 切到 fallback 模式
export STOCK_FETCHER__SOURCE_STRATEGY=fallback

# 3. 跑日更
uv run python scripts/daily_pipeline.py
```

---

## 配置项

`config/settings.yaml`：

```yaml
fetcher:
  rate_limit_per_sec: 5
  retry_max: 3
  retry_backoff: 2.0
  timeout: 30
  batch_size: 100
  source_strategy: akshare              # akshare | tushare | fallback
  tushare_rate_limit_per_min: 500       # 按会员等级调整
  fallback_alert_threshold_per_hour: 5  # 1h 内降级 ≥ 此值，告警
```

`config/secrets.yaml`（不入 git）：

```yaml
tushare:
  token: "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

环境变量覆盖（优先级最高，CI 友好）：

| 变量 | 等价配置 |
|---|---|
| `STOCK_FETCHER__SOURCE_STRATEGY` | `fetcher.source_strategy` |
| `STOCK_TUSHARE__TOKEN` | `tushare.token` |

---

## 接口 → 数据源映射

各模式下每个抓取方法实际走哪个源：

| 抓取方法 | `akshare` | `tushare` | `fallback` |
|---|---|---|---|
| `fetch_kline_daily` | AKShare `stock_zh_a_hist` | Tushare `pro_bar` (qfq/hfq) | TS 主 / AK 备 |
| `fetch_stock_basic` | AKShare `stock_info_a_code_name` | Tushare `stock_basic` | TS 主 / AK 备 |
| `fetch_calendar` | AKShare `tool_trade_date_hist_sina` | Tushare `trade_cal` | TS 主 / AK 备 |
| `fetch_financial_report` | AKShare `stock_financial_abstract` | Tushare `fina_indicator` | TS 主 / AK 备 |
| `fetch_north_money` | AKShare `stock_hsgt_hist_em` | Tushare `moneyflow_hsgt` | TS 主 / AK 备 |
| `fetch_dragon_tiger` | AKShare `stock_lhb_detail_em` | Tushare `top_list`（按日循环） | TS 主 / AK 备 |

---

## 字段口径对齐

两个数据源的字段经 fetcher 内部归一化后**输出 schema 完全一致**（见 `_normalize_tushare_*` 与 `_normalize_kline`）。下游 `loader` / `validator` / `factors` 模块无需关心数据来源。

### kline_daily 字段映射

| 项目字段 | AKShare | Tushare | 关键换算 |
|---|---|---|---|
| `date` | `日期` (str) | `trade_date` (str YYYYMMDD) | 都转 `date` 类型 |
| `code` | `股票代码` | `ts_code` | TS 去掉 `.SH/.SZ/.BJ` 后缀 |
| `open/high/low/close` | `开盘/最高/最低/收盘` | `open/high/low/close` | 直接映射 |
| `volume` | `成交量` (手) | `vol` (手) | int64 |
| `amount` | `成交额` (元) | `amount` (千元) | **TS × 1000** |
| `turnover` | `换手率` (%) | 缺失 | AK ÷ 100；TS 置 NaN（需 daily_basic 补） |
| `pct_change` | `涨跌幅` (%) | `pct_chg` (%) | 都 ÷ 100 |

### stock_basic 字段映射

| 项目字段 | AKShare | Tushare |
|---|---|---|
| `code` | `code` | `symbol`（去后缀） |
| `name` | `name` | `name` |

> Tushare 还带 `industry/area/list_date`，本期 schema 不暴露，但保留在 raw 层供下游使用。

### trade_calendar 字段映射

| 项目字段 | AKShare | Tushare |
|---|---|---|
| `date` | `trade_date` | `cal_date` |
| `is_open` | 默认 1（AK 只返开市日） | `is_open`（0/1 都返）→ 过滤为 1 |

### north_money 字段映射（口径不完全对齐）

| 项目字段 | AKShare | Tushare | 备注 |
|---|---|---|---|
| `date` | `日期` | `trade_date` | — |
| 净额 | `成交净买额` (亿元) | `north_money` (百万元) | **单位不同，未在 fetcher 内统一**，由 storage/loader 层处理 |

> ⚠️ 北向接口的字段语义在两个源间差异较大，**fallback 模式下两个源数据不能直接相加平均**。对账见 P6。

---

## FallbackFetcher 行为细节

### 降级触发条件

主源调用抛以下任一异常 → 调备源：

- `FetcherError`（已耗尽 retry）
- `FetcherRateLimitError`（立即降级，不再 retry）

**不**触发降级：

- 主源返回合法但**为空**的 DataFrame（视为业务上确实无数据）
- `ValueError` / `TypeError` 等参数错误（说明上游调用有问题，应抛给调用方）

### 主备同时失败

抛 `FetcherError`，message 含两个源的异常字符串，`__cause__` 指向备源异常。

```python
try:
    df = fetcher.fetch_kline_daily("600519", start, end)
except FetcherError as exc:
    # 主备都挂了，需要人工介入
    ...
```

### 审计与统计

- **内存计数器**：`FallbackFetcher.stats.snapshot()` 返回每方法的 primary_success / backup_success / fallback_count / total_failure
- **持久化审计**：`data/audit/fallback_events.jsonl`，每条 jsonl 记录降级/双失败事件，含 ts / method / status / primary_error / backup_error

---

## 切换 checklist

从默认 `akshare` 升级到 `fallback`：

- [ ] 在 https://tushare.pro 注册并充值 5000 积分（约 200 元/年）
- [ ] 配置 `config/secrets.yaml`：`tushare.token: "..."`
- [ ] 跑 `uv run python scripts/verify_tushare_token.py` 确认 6/6 接口可用
- [ ] 跑 `uv run pytest tests/unit/data/test_tushare_fetcher.py tests/unit/data/test_fallback_fetcher.py -v` 确认单测通过
- [ ] 跑双源对账脚本 `scripts/verify_dual_source.py`（P6 提供）确认字段口径一致
- [ ] 切配置：`export STOCK_FETCHER__SOURCE_STRATEGY=fallback`
- [ ] 灰度：先在小股票池跑 1-2 天，观察 `data/audit/fallback_events.jsonl`

---

## 回滚

```bash
# 立即回到原行为
export STOCK_FETCHER__SOURCE_STRATEGY=akshare
# 或在 settings.yaml 改 source_strategy: akshare
```

无需重启调度，下一次 `default_fetcher()` 调用就会拿到 AKShareFetcher。

---

## 相关代码位置

- 抽象基类：`src/data/fetcher.py:Fetcher`
- AKShare 实现：`src/data/fetchers/akshare.py`
- Tushare 实现：`src/data/fetchers/tushare.py`
- 双源容灾：`src/data/fetchers/fallback.py`
- 工厂：`src/data/fetcher.py:default_fetcher`
- 配置：`src/settings.py:FetcherConfig` / `TushareConfig`
- 验证脚本：`scripts/verify_tushare_token.py`
- 设计文档：`feature/DUAL_SOURCE_FETCHER.md`
