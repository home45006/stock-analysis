# 4 策略 5 年回测对比（合成数据）

区间：2021-06-01 → 2026-05-08；初始资金 1,000,000；最大持仓 5
基础数据：30 只股票 × 5 年合成日 K（见 `scripts/seed_synthetic_data.py`）

| 策略 | 总收益 | 年化 | 最大回撤 | 波动 | 夏普 | 卡玛 | 交易笔数 | 耗时 |
|---|---|---|---|---|---|---|---|---|
| trend_ma | +2187.20% | +84.48% | -33.92% | 34.49% | 1.89 | 2.49 | 5 | 9.6s |
| macd_momentum | +1116.79% | +63.05% | -37.71% | 38.96% | 1.40 | 1.67 | 5 | 39.5s |
| oversold_rebound | +222.46% | +25.74% | -57.66% | 26.69% | 0.92 | 0.45 | 5 | 114.1s |
| industry_rotation | +353.37% | +34.41% | -14.26% | 17.94% | 1.63 | 2.41 | 5 | 18.9s |

## 详细 run_id
- **trend_ma**：`trend_ma_20260510T011932_b0c21b`，参数 {"short_window": 5, "long_window": 20, "vol_filter": 1.2}
- **macd_momentum**：`macd_momentum_20260510T012011_f3bb4e`，参数 {"fast": 12, "slow": 26, "signal_period": 9, "min_hist": 0.0}
- **oversold_rebound**：`oversold_rebound_20260510T012206_2048c4`，参数 {"rsi_window": 14, "rsi_threshold": 30.0, "drawdown_threshold": 0.1, "drawdown_window": 20}
- **industry_rotation**：`industry_rotation_20260510T012224_1f4d11`，参数 {"momentum_window": 20, "top_k_per_industry": 3, "min_momentum": 0.0}