# 数据字典

> 项目所有数据表与字段的权威定义。歧义零容忍：每个字段的含义、单位、口径、空值处理在此唯一定义。任何实现都必须严格符合本字典。

---

## 通用约定

- **时区**：所有时间字段统一为 UTC+8（北京时间）
- **金额单位**：默认"元"；明确为"万元/亿元"时在字段名加 `_wan`/`_yi` 后缀
- **百分比**：以小数表示（5% = 0.05），字段名加 `_pct` 后缀
- **股票代码**：6 位数字字符串，如 `'600519'`；带交易所前缀时用 `'sh.600519'` / `'sz.000001'`
- **空值**：缺失数据用 NaN（数值）/ NULL（字符串）；停牌成交量为 0 而非 NaN
- **日期**：`date` 类型；时间戳用 `timestamp` 类型，精度到秒

---

## kline_daily_qfq — 前复权日线

存储路径：`data/processed/kline_daily_qfq.parquet`，按 `date` 分区。

| 字段 | 类型 | 单位 | 说明 | 来源 |
|---|---|---|---|---|
| date | date | — | 交易日 | AKShare `stock_zh_a_hist` |
| code | varchar(10) | — | 股票代码（6 位） | 同上 |
| open | double | 元 | 开盘价（前复权） | 同上 |
| high | double | 元 | 最高价（前复权） | 同上 |
| low | double | 元 | 最低价（前复权） | 同上 |
| close | double | 元 | 收盘价（前复权） | 同上 |
| volume | bigint | 股 | 成交量 | 同上 |
| amount | double | 元 | 成交额 | 同上 |
| turnover | double | 小数 | 换手率（流通股口径） | 同上 |
| pct_change | double | 小数 | 当日涨跌幅 | 计算 |
| is_trading | tinyint | — | 是否正常交易（0=停牌，1=交易） | 计算 |

**注意**：
- 价格字段必须是**前复权**口径，用于技术分析与回测
- `volume` 单位是"股"不是"手"
- `turnover` 是小数（0.05 表示 5%），不是百分数
- 停牌日 `is_trading=0`，OHLC 沿用前一交易日收盘价填充，volume/amount=0

---

## kline_daily_raw — 不复权日线

同 `kline_daily_qfq`，但价格不做复权。用于计算市值、市盈率等需要"真实价格"的因子。

存储路径：`data/processed/kline_daily_raw.parquet`

---

## stock_basic — 股票基本信息

存储路径：`data/processed/stock_basic.parquet`，每日全量更新。

| 字段 | 类型 | 说明 |
|---|---|---|
| code | varchar(10) | 股票代码 |
| name | varchar(20) | 当前股票简称 |
| exchange | varchar(4) | `SH`/`SZ`/`BJ` |
| board | varchar(16) | `main`(主板) / `gem`(创业板) / `star`(科创板) / `bj`(北交所) |
| industry_l1 | varchar(40) | 申万一级行业 |
| industry_l2 | varchar(40) | 申万二级行业 |
| industry_l3 | varchar(40) | 申万三级行业 |
| list_date | date | 上市日期 |
| delist_date | date | 退市日期，未退市为 NULL |
| status | varchar(8) | `normal` / `st` / `*st` / `suspended` / `delisted` |
| total_share | bigint | 总股本（股） |
| float_share | bigint | 流通股本（股） |

---

## financial_report — 财务报表

存储路径：`data/processed/financial.parquet`

| 字段 | 类型 | 单位 | 说明 |
|---|---|---|---|
| code | varchar(10) | — | 股票代码 |
| period | varchar(8) | — | 报告期，如 `'2025Q3'` |
| ann_date | date | — | 公告披露日期（用于无未来函数对齐） |
| revenue | double | 元 | 营业收入 |
| net_profit | double | 元 | 归母净利润 |
| op_profit | double | 元 | 营业利润 |
| total_assets | double | 元 | 总资产 |
| total_liab | double | 元 | 总负债 |
| total_equity | double | 元 | 股东权益合计 |
| op_cash_flow | double | 元 | 经营活动现金流净额 |
| eps | double | 元 | 每股收益 |
| roe | double | 小数 | 净资产收益率 |
| ... | | | 其余字段见 SCHEMAS/financial_full.md |

**关键约束**：
- 任何使用财务数据的代码必须按 `ann_date` 对齐，不允许按 `period` 直接 join
- 后续公告修正旧报告时，新数据覆盖旧数据，原数据进 `financial_revisions/`

---

## factors_daily — 截面因子宽表

存储路径：`data/processed/factors_daily.parquet`，按 `date` 分区。

主键：`(date, code)`

字段命名规范：`{类别}_{指标}_{窗口}_{修饰}`

| 前缀 | 类别 |
|---|---|
| `tech_` | 技术指标 |
| `fund_` | 基本面 |
| `flow_` | 资金流 |
| `sent_` | 舆情/情绪 |
| `risk_` | 风控类（波动、流动性） |
| `meta_` | 元数据（行业、市值分位） |

具体因子见 [`FACTOR_BOOK.md`](../04_domain/FACTOR_BOOK.md)。

---

## signals — 策略信号日志

见 [`signal-schema.md`](../02_api/signal-schema.md) 的"持久化 Schema"章节。

---

## north_money — 北向资金

存储路径：`data/processed/north_money.parquet`

| 字段 | 类型 | 单位 | 说明 |
|---|---|---|---|
| date | date | — | 交易日 |
| code | varchar(10) | — | 股票代码 |
| hold_share | bigint | 股 | 北向持股数量 |
| hold_market_value | double | 元 | 北向持股市值 |
| hold_ratio | double | 小数 | 占流通股比例 |
| net_inflow | double | 元 | 当日净流入金额（含 NaN 表示当日不在标的内） |

---

## dragon_tiger — 龙虎榜

存储路径：`data/processed/dragon_tiger.parquet`

| 字段 | 类型 | 说明 |
|---|---|---|
| date | date | 上榜日期 |
| code | varchar(10) | 股票代码 |
| reason | varchar(40) | 上榜原因（涨幅偏离、振幅、换手率等） |
| buyer_top5 | json | 买入前 5 营业部 |
| seller_top5 | json | 卖出前 5 营业部 |
| net_buy | double | 净买入（元） |

---

## calendar — 交易日历

存储路径：`data/processed/calendar.parquet`

| 字段 | 类型 | 说明 |
|---|---|---|
| date | date | 日期 |
| is_trading | tinyint | 是否交易日 |
| pre_close_date | date | 上一交易日 |
| next_open_date | date | 下一交易日 |

---

## meta — 系统元数据

`data/meta/last_update.json`：

```json
{
    "kline_daily_qfq": {
        "last_date": "2026-05-09",
        "updated_at": "2026-05-09T17:15:23+08:00"
    },
    "financial": {
        "last_period": "2025Q3",
        "last_ann_date": "2025-10-30",
        "updated_at": "2026-05-09T17:08:11+08:00"
    }
}
```

---

## 字段命名规范

新增字段必须遵守：

1. **snake_case**，全小写，下划线分隔
2. **类别前缀**：因子表用 `tech_/fund_/flow_/sent_/risk_/meta_`
3. **窗口与单位后缀**：`_5d`（5 日）、`_pct`（小数百分比）、`_yi`（亿元）
4. **避免歧义**：如 `pe_ttm` 比 `pe` 好；`market_cap_total_yi` 比 `mc` 好
5. **必须登记**：新字段加入本字典与 `FACTOR_BOOK.md`，否则不允许写入存储

---

## 修订历史

| 日期 | 版本 | 修订人 | 说明 |
|---|---|---|---|
| 2026-05-09 | v1.0 | 项目作者 | 初版 |
