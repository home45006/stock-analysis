# 端到端流水线验证报告（合成数据）

> ⚠️ **重要警示**：本报告基于 `scripts/seed_synthetic_data.py` 生成的合成数据。
> 合成数据有正向 drift 偏置且无大幅熊市，**所有数字都不能用于评估策略真实表现**。
> 本报告唯一目的是验证从"数据 → 因子 → 信号 → 回测"全流水线在真实 parquet 上跑通。

## 输入

- **股票池**：30 只（6 行业 × 5 只）
- **行情数据**：5 年日 K，每只股票 1305 个交易日
- **数据落盘**：
  - `data/processed/kline_daily_qfq/` — 1305 个分区文件
  - `data/processed/stock_basic.parquet`
  - `data/processed/calendar.parquet`
  - `data/processed/factors_daily/date=2026-05-08/` — 14 个因子全部 100% 覆盖率
  - `data/processed/signals/date=2026-05-08/` — 13 只入选

## 4 策略 5 年回测对比

区间：2021-06-01 → 2026-05-08；初始资金 1,000,000；最大持仓 5

| 策略 | 总收益 | 年化 | 最大回撤 | 波动 | 夏普 | 卡玛 | 交易笔数 | 耗时 |
|---|---|---|---|---|---|---|---|---|
| trend_ma | +2187.20% | +84.48% | -33.92% | 34.49% | 1.89 | 2.49 | 5 | 9.6s |
| macd_momentum | +1116.79% | +63.05% | -37.71% | 38.96% | 1.40 | 1.67 | 5 | 39.5s |
| oversold_rebound | +222.46% | +25.74% | -57.66% | 26.69% | 0.92 | 0.45 | 5 | 114.1s |
| industry_rotation | +353.37% | +34.41% | -14.26% | 17.94% | 1.63 | 2.41 | 5 | 18.9s |

## 流水线验证清单

- [x] Validator HARD/SOFT 规则在真实 parquet 上跑通
- [x] Storage 原子写、按 date 分区、PK 去重 upsert 全部工作
- [x] Loader 在 39k 行 × 5 年数据上稳定查询，加内存缓存后 < 1ms 切片
- [x] 因子 orchestrator 在真实 parquet 上覆盖率 100%
- [x] Watchlist build_watchlist + persist_signals 写出真实 signals 表
- [x] 4 个策略 5 年回测全部产生信号、产生交易、收敛
- [x] 回测引擎完整跑过 1305 个交易日 × 30 只股票，无报错
- [x] CLI 全套子命令 (`init` / `factors recompute` / `signal` / `backtest`) 工作
- [x] BacktestResult 持久化（config/metrics/equity/trades/positions/signals）

## 暴露的真实问题 + 已修复

跑这次端到端我们发现并修复了下面的问题：

1. **`compute_factors(as_of=...)` 类型不匹配**
   - DuckDB 返回 Timestamp 但 `as_of` 是 date，`==` 永远 false
   - 修复：把 date 列统一转 `datetime.date`，as_of 也归一化

2. **回测引擎 `_prev_close_map` 全表扫描**
   - 每个交易日 `panel[panel["date"] == prev_day]` 全扫 39k 行
   - 修复：预计算 `close_by_date` 字典，O(1) 查询

3. **回测引擎 `_portfolio_value` 每持仓全表扫描**
   - 每天 mark-to-market 都对每只持仓做全表 `today_df[today_df["code"] == code]`
   - 修复：新增 `_portfolio_value_fast` 用预计算的 close 字典

4. **Loader 重复 DuckDB 查询**
   - 策略每天调用 `loader.get_kline(codes, start, end)`，5220 次重复 DuckDB 查询
   - 修复：内存 LRU cache，第一次拉全量后续切片

5. **策略冗余 rolling 计算**
   - `trend_ma` 4 次 rolling，每次都重算同一窗口
   - `oversold_rebound`、`macd_momentum`、`industry_rotation` 都有冗余 sort_values / astype / reset_index
   - 修复：尽量用 numpy 切片，去掉冗余 pandas 操作

**性能提升**：trend_ma 5 年回测从 > 3 分钟 降到 9.6 秒（~20×）。

## 下一步建议

按真实业务优先级：

1. **真实数据验证**：当能拉到 AKShare 数据后，重跑这套流水线。合成数据下的"夏普 1.89"
   不可信，真实数据下回归到 0.5-1.0 是正常的。
2. **走出样本测试**：4 个策略各做 70/30 in-sample/out-sample，差异 < 30% 才进 v1.0。
3. **参数扫描**：trend_ma 的 `(short_window, long_window)` 网格搜索，看稳健性。
4. **加更多因子**：FACTOR_BOOK.md 里还有不少未实现（PE 分位、ROE-TTM、增速等）。
5. **真实基准**：现在 benchmark 是常数 1.0，需要接入沪深300 真实指数。
