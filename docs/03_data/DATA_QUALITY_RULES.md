# 数据校验规则

> Validator 模块的执行依据。所有从 Fetcher 抓取的数据必须通过本文档定义的校验后才能写入主存储。校验失败的数据进入 `data/quarantine/` 隔离区并触发告警。

---

## 校验层次

按严重程度分三档：

- **HARD（硬规则）**：违反则**拒绝写入**主表，进隔离区，告警
- **SOFT（软规则）**：违反则**写入但打标**，记录到 `data/audit/`，告警
- **INFO（提示）**：仅记录到日志，不告警

---

## kline_daily_qfq 校验

### HARD

| 规则 | 校验逻辑 |
|---|---|
| K1 | `date` 不为空且为合法交易日 |
| K2 | `code` 6 位数字字符串 |
| K3 | `open, high, low, close` 都不为空，且 > 0 |
| K4 | `high >= max(open, close)` 且 `low <= min(open, close)` |
| K5 | `high >= low` |
| K6 | `volume >= 0`，`amount >= 0` |
| K7 | 当日 `is_trading=1` 时 `volume > 0`（停牌当日成交量必为 0） |
| K8 | 同一 `(date, code)` 不允许重复 |

### SOFT

| 规则 | 校验逻辑 | 触发处理 |
|---|---|---|
| K9 | 当日涨跌幅 \|pct_change\| ≤ 板块涨跌停限制 + 0.5% 容错 | 记录"疑似复权错误" |
| K10 | 当日 `volume > 0` 但 `amount == 0`（或反之） | 记录"成交数据矛盾" |
| K11 | 与前一交易日相比，`close` 变化超过该股票 30 日波动率的 5 倍 | 记录"异常波动" |
| K12 | 与上次抓取相比，历史数据发生变化 | 记录"历史数据被修改" |

### INFO

| 规则 | 说明 |
|---|---|
| K13 | `turnover > 1.0`（换手率超过 100%，理论上小盘股可能发生） |

---

## financial_report 校验

### HARD

| 规则 | 校验逻辑 |
|---|---|
| F1 | `period` 格式 `YYYY[Q1\|Q2\|Q3\|Q4]` |
| F2 | `ann_date >= period 最后一天`（公告必在报告期之后） |
| F3 | `total_assets = total_liab + total_equity`（资产负债平衡，容差 < 0.5%） |
| F4 | `total_assets > 0` |
| F5 | 同一 `(code, period)` 不允许重复（修订需走单独流程） |

### SOFT

| 规则 | 校验逻辑 | 触发处理 |
|---|---|---|
| F6 | `ann_date` 距 `period 最后一天` 超过 6 个月 | 记录"披露异常迟" |
| F7 | 关键字段（revenue, net_profit）相比上期变化 > 200% | 记录"剧烈变化" |
| F8 | 同 `(code, period)` 重新抓到的数据与已有不一致 | 写入 `data/audit/financial_revisions.parquet` 并保留新版本 |

---

## stock_basic 校验

### HARD

| 规则 | 校验逻辑 |
|---|---|
| B1 | `code` 6 位且与 `exchange` 一致（SH 以 6 开头、SZ 以 0/3 开头、BJ 以 4/8 开头） |
| B2 | `total_share >= float_share > 0` |
| B3 | `list_date <= 当日`，`delist_date IS NULL OR delist_date >= list_date` |

### SOFT

| 规则 | 触发处理 |
|---|---|
| B4 | 股票名称变化（如加 ST 标记） | 记录到 `data/audit/name_changes.parquet` |
| B5 | 行业分类变化 | 记录到 `data/audit/industry_changes.parquet` |

---

## north_money 校验

### HARD

| 规则 | 校验逻辑 |
|---|---|
| N1 | `hold_share >= 0`，`hold_market_value >= 0` |
| N2 | `hold_ratio` 在 [0, 1] 范围 |

---

## 跨日一致性

### SOFT

| 规则 | 校验逻辑 |
|---|---|
| C1 | 当日 `open` 应在 `[前日 close × (1-涨停幅度), 前日 close × (1+涨停幅度)]` 范围内 |
| C2 | `total_share` 日变化 > 5% 时记录（除权除息或定增） |

---

## 数据修订处理

A股财务、行业分类、股本等存在事后修订。处理原则：

1. 主表始终持有"最新版本"
2. 旧版本进入 `data/audit/{table}_revisions.parquet`，含 `(snapshot_at, fields_diff)`
3. 任何修订触发告警
4. 回测代码使用 `as_of` 参数从 `audit/` 重建"当时可知"快照（避免未来函数）

---

## 隔离区管理

`data/quarantine/` 结构：

```
quarantine/
├── kline_daily_qfq/
│   └── {抓取日期}_{原因}.parquet
└── financial/
    └── ...
```

每周人工审阅一次（dashboard 提供"待审清单"页）。决定：

- 修复后重抓：移回主流程
- 数据源问题无法修复：标记并跳过
- 误报：调整规则

---

## 校验执行接口

```python
from src.data.validator import validate, ValidationResult

result: ValidationResult = validate(
    df=raw_df,
    schema_name="kline_daily_qfq",
)
# result.passed: bool
# result.hard_violations: list[ViolationReport]
# result.soft_violations: list[ViolationReport]
# result.clean_df: pd.DataFrame  # 通过校验的数据
# result.quarantine_df: pd.DataFrame  # 进隔离区的数据
```

---

## 规则维护

新增规则需要：

1. 在本文档登记（编号顺延）
2. 在 `src/data/validator/rules/{schema}.py` 实现
3. 添加单元测试
4. 在 PR 描述里说明触发场景与误报率预估

废弃规则需要：

1. 标注 `[Deprecated since YYYY-MM-DD]`
2. 至少保留一个版本周期再删除
