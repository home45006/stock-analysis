# 回测验证清单

> A股回测最容易"虚高"。本文档定义回测必须通过的硬性检查项与软性检查项。每次回测引擎运行时自动检查 HARD 项，未通过则拒绝输出结果。

---

## 为什么需要这份清单

A股回测虚高的常见原因：

- 用了未来才知道的数据（未来函数）
- 没考虑 T+1（当日买进当日卖出）
- 涨停可买、跌停可卖（实际买不到/卖不出）
- 没扣印花税与滑点（每笔白赚 0.3%）
- 在停牌日开仓（实际不可能）
- 用了 ST/退市股（流动性极差）

任何一条遗漏，5 年回测结果可能从 -10% 看成 +50%。

---

## HARD 检查项（必通过）

### 1. 数据完整性

- [ ] 价格使用**前复权**口径（`adjust='qfq'`）
- [ ] 时间序列按交易日历对齐（无周末/节假日）
- [ ] 全部使用的因子在回测期内非空率 > 80%

**违反处理**：抛 `BacktestValidationError`，回测拒绝运行。

---

### 2. 无未来函数

- [ ] `as_of` 日的信号只用了 `as_of` 当日及之前的数据
- [ ] 所有滚动窗口完全在 `as_of` 之前（如 `MA(close[-N : -0])`，不含未来）
- [ ] 财务数据按 `ann_date` 对齐而非 `period`
- [ ] 行业分类、股本等元数据使用历史快照

**自动检查**：

- 引擎会随机抽 N 个历史日期 D，对比"当时计算的因子"与"使用 as_of=D 重算的因子"，要求完全一致

---

### 3. T+1 约束

- [ ] 当日买入的股票在当日不可卖出
- [ ] 卖出后资金 T+1 才可用于新开仓

**违反处理**：默认 `enforce_t_plus_1=True`，引擎层强制实现。手动关闭需要在配置中显式 `enforce_t_plus_1=False` 并在回测报告中显著标注。

---

### 4. 涨跌停约束

- [ ] 当日收盘涨停（涨停价附近且涨幅达到上限）→ 买入拒单
- [ ] 当日收盘跌停 → 卖出拒单
- [ ] 一字板（开盘即涨停且全天无成交）→ 买入卖出均拒单
- [ ] 涨跌停判断使用对应板块的限制（主板 10%、创业板/科创板 20%、ST 5%）

**违反处理**：默认 `enforce_price_limit=True`。

---

### 5. 停牌约束

- [ ] 停牌日不允许开仓与平仓
- [ ] 持仓股票停牌时按"持有不动"处理，但当期收益记 0

**违反处理**：默认 `enforce_suspension=True`。

---

### 6. ST / 新股过滤

- [ ] 默认剔除 ST/*ST/退市整理期股票
- [ ] 默认剔除上市不足 60 天的新股

**违反处理**：默认 `exclude_st=True`、`exclude_new_listing_days=60`。手动放开需要在配置中显式说明并在报告中标注。

---

### 7. 交易成本

- [ ] 印花税（卖出 0.05%）已计入
- [ ] 佣金（默认万 2.5，最低 5 元/笔）已计入
- [ ] 滑点（默认买卖各 0.1%）已计入

**违反处理**：默认参数已开启。任何参数小于默认（如 `slippage=0`）需要在报告显著标注。

---

### 8. 持仓约束

- [ ] 现金充足才能开仓（不允许透支）
- [ ] 单笔买入数量按 100 股整数倍取整（A股最小交易单位）
- [ ] 单只持仓上限（默认 10% 资金）
- [ ] 同时持仓数量 ≤ `max_positions`

**违反处理**：引擎层强制实现。

---

## SOFT 检查项（强烈建议通过）

### 9. 走出样本测试

- [ ] 用前 70% 时间窗口调参，后 30% 时间窗口验证
- [ ] in-sample 与 out-of-sample 关键指标差异 < 30%（夏普、年化）

**违反处理**：报告中显著标注"未通过样本外验证"。

---

### 10. 参数敏感性

- [ ] 关键参数小幅扰动（±20%）后，年化收益变化 < 30%
- [ ] 不存在"参数甜蜜点"（参数稍变就崩）

**违反处理**：报告中标注"参数敏感"并展示敏感性热力图。

---

### 11. 与基准对比

- [ ] 回测结果与基准（默认沪深300）对比展示
- [ ] 计算超额收益、信息比率、α、β

---

### 12. 极端时段表现

- [ ] 检查 2015 股灾、2018 熊市、2020 疫情、2024 等极端时段的表现
- [ ] 最大回撤是否可接受（建议 < 30%）

---

### 13. 交易频率合理性

- [ ] 换手率不应过高（年化 > 10 倍提示成本侵蚀严重）
- [ ] 平均持仓天数符合策略预期（趋势策略 > 5 天）

---

### 14. 集中度

- [ ] 收益是否集中于少数几只"幸运股"（删除最赚的 5 只后整体表现是否塌方）
- [ ] 行业分布是否过度集中（单行业 > 50% 风险高）

---

## 报告中必须包含的字段

回测报告（参见 `BACKTEST_REPORT_TEMPLATE.md`）必须显示：

| 字段 | 说明 |
|---|---|
| 验证清单勾选状态 | HARD 全部通过，SOFT 至少标注未通过项 |
| 实际使用的成本参数 | fee_rate / fee_min / stamp_duty / slippage |
| 是否启用 A股约束 | T+1 / 涨跌停 / 停牌 / ST 过滤 |
| in-sample / out-of-sample 对比 | 至少夏普与年化的差异 |
| 参数敏感性概要 | 关键参数 ±20% 后的指标变化 |

---

## 引擎实现要求

```python
# src/backtest/engine.py
def run_backtest(config: BacktestConfig) -> BacktestResult:
    # 1. 配置预检
    _validate_config(config)            # HARD 1, 7

    # 2. 数据准备
    data = _prepare_data(config)
    _check_no_future_function(data, config)   # HARD 2
    _check_data_coverage(data)          # HARD 1

    # 3. 模拟撮合
    portfolio = _simulate(
        data=data,
        config=config,
        rules=[
            EnforceT1(),                # HARD 3
            EnforcePriceLimit(),        # HARD 4
            EnforceSuspension(),        # HARD 5
            ExcludeST(),                # HARD 6
            EnforceCosts(),             # HARD 7
            EnforcePositionLimits(),    # HARD 8
        ],
    )

    # 4. SOFT 检查（不阻断，仅生成 warnings）
    warnings = []
    warnings.extend(_check_oos(portfolio, config))             # SOFT 9
    warnings.extend(_check_param_sensitivity(config))          # SOFT 10
    warnings.extend(_check_extreme_periods(portfolio))         # SOFT 12
    warnings.extend(_check_concentration(portfolio))           # SOFT 14

    return BacktestResult(..., warnings=warnings)
```

---

## 自查口诀

跑回测前默念：

> 复权对了吗？T+1 守了吗？涨停拒了吗？印花税扣了吗？停牌跳了吗？ST 滤了吗？未来函数有吗？走出样本验了吗？

任一答 "不知道"，结果就不可信。
