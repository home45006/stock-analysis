# 因子说明书

> 项目所有因子的权威定义。每个因子有唯一定义、唯一实现位置、唯一字段名。新增因子必须先登记本文档。

---

## 命名规范

`{类别前缀}_{指标}_{窗口}_{修饰}`

| 前缀 | 类别 | 实现位置 |
|---|---|---|
| `tech_` | 技术指标 | `src/indicators/technical.py` |
| `fund_` | 基本面 | `src/fundamentals/scorer.py` |
| `flow_` | 资金流 | `src/sentiment/flow.py` |
| `sent_` | 舆情/情绪 | `src/sentiment/news.py` |
| `risk_` | 风控（流动性、波动） | `src/indicators/risk.py` |
| `meta_` | 元数据（市值、行业分位） | `src/indicators/meta.py` |

修饰后缀示例：`_pct`（小数百分比）、`_pct_ind`（行业分位）、`_zscore`、`_chg`（变化）。

---

## 因子条目模板

每个因子按下述模板说明：

```
### {factor_name}

- **类别**：技术 / 基本面 / 资金 / 舆情 / 风控 / 元数据
- **公式**：用变量定义说清如何计算
- **经济含义**：一句话解释为什么有效
- **适用场景**：趋势/震荡/牛/熊/全市场
- **失效情境**：什么时候这个因子会骗人
- **参数与默认值**：列出可调参数
- **实现位置**：源码路径
```

---

# 一、技术类（tech_）

### tech_ma{N}

- **公式**：`MA(close, N) = mean(close[t-N+1 : t])`
- **经济含义**：N 日平均成本，反映中期趋势中枢
- **常用窗口**：5、10、20、60、120、250
- **适用场景**：趋势市
- **失效情境**：震荡市频繁穿越，假信号多
- **实现位置**：`indicators/technical.py::ma()`

### tech_ema{N}

- **公式**：`EMA = α × close + (1-α) × EMA[t-1]`，α=2/(N+1)
- **经济含义**：指数加权均价，对近期价格更敏感
- **常用窗口**：12、26
- **实现位置**：`indicators/technical.py::ema()`

### tech_macd / tech_macd_signal / tech_macd_hist

- **公式**：
  - `DIF = EMA(close, 12) - EMA(close, 26)`
  - `DEA = EMA(DIF, 9)`
  - `MACD = (DIF - DEA) × 2`
- **经济含义**：DIF 上穿 DEA = 金叉，下穿 = 死叉；柱状图反映动能强度
- **适用场景**：中期趋势启动/反转
- **失效情境**：震荡市频繁交叉
- **实现位置**：`indicators/technical.py::macd()`

### tech_rsi{N}

- **公式**：`RSI = 100 × (avg_gain / (avg_gain + avg_loss))`，窗口 N
- **常用 N**：6、12、14
- **经济含义**：超买超卖指标。> 70 超买，< 30 超卖
- **适用场景**：震荡市
- **失效情境**：强趋势中超买可以持续超买
- **实现位置**：`indicators/technical.py::rsi()`

### tech_boll_upper / tech_boll_mid / tech_boll_lower

- **公式**：
  - `MID = MA(close, 20)`
  - `UPPER = MID + 2 × std(close, 20)`
  - `LOWER = MID - 2 × std(close, 20)`
- **经济含义**：股价在通道内运行，触及边缘可能反转
- **实现位置**：`indicators/technical.py::bollinger()`

### tech_kdj_k / tech_kdj_d / tech_kdj_j

- **公式**：经典 9 日 RSV，K=2/3 prev_K + 1/3 RSV，D=2/3 prev_D + 1/3 K，J=3K-2D
- **适用场景**：短中期反转
- **实现位置**：`indicators/technical.py::kdj()`

### tech_atr{N}

- **公式**：`TR = max(high-low, |high-prev_close|, |low-prev_close|)`，`ATR = MA(TR, N)`
- **常用 N**：14
- **经济含义**：真实波动幅度，用于动态止损与仓位计算
- **实现位置**：`indicators/technical.py::atr()`

### tech_volume_ratio_{N}d

- **公式**：`今日 volume / mean(volume[t-N : t-1])`
- **经济含义**：量能放大倍数；> 1.5 显著放量
- **实现位置**：`indicators/technical.py::volume_ratio()`

### tech_new_high_{N}d / tech_new_low_{N}d

- **公式**：当日 close 是否为过去 N 日最高/最低
- **经济含义**：突破/破位信号
- **实现位置**：`indicators/technical.py::new_high_low()`

---

# 二、基本面类（fund_）

### fund_pe_ttm

- **公式**：`market_cap / 滚动 4 季度净利润之和`
- **数据要求**：用不复权市值；净利润按 `ann_date` 对齐
- **失效情境**：净利润为负时无意义；周期股顶部 PE 低、底部 PE 高
- **实现位置**：`fundamentals/valuation.py::pe_ttm()`

### fund_pe_pct_ind

- **公式**：当前 PE 在该股票同行业近 5 年的分位数
- **经济含义**：相对估值，剔除行业差异
- **实现位置**：`fundamentals/valuation.py::pe_industry_percentile()`

### fund_pb

- **公式**：`market_cap / 净资产`
- **失效情境**：金融股 PB 低不一定便宜；轻资产公司 PB 高不一定贵
- **实现位置**：`fundamentals/valuation.py::pb()`

### fund_peg

- **公式**：`PE / 利润增速 × 100`
- **经济含义**：估值与成长匹配度，< 1 为低估
- **实现位置**：`fundamentals/valuation.py::peg()`

### fund_roe_ttm

- **公式**：滚动 4 季度净利润 / 平均净资产
- **经济含义**：股东回报率，长期 > 15% 为优质企业候选
- **实现位置**：`fundamentals/profitability.py::roe_ttm()`

### fund_revenue_yoy / fund_profit_yoy

- **公式**：营收/利润同比增速
- **失效情境**：基数效应（去年同期异常时）
- **实现位置**：`fundamentals/growth.py`

### fund_op_cash_flow_quality

- **公式**：经营性现金流 / 净利润
- **经济含义**：> 1 表示利润有现金流支撑；< 0.5 警惕白条利润
- **实现位置**：`fundamentals/quality.py`

---

# 三、资金流类（flow_）

### flow_north_hold_chg_{N}d

- **公式**：北向持股数量 N 日变化
- **经济含义**：聪明钱的流向；持续增持视为看好
- **实现位置**：`sentiment/flow.py::north_change()`

### flow_main_inflow_{N}d

- **公式**：N 日主力净流入金额（大单+特大单口径）
- **数据来源**：AKShare `stock_individual_fund_flow`
- **实现位置**：`sentiment/flow.py::main_inflow()`

### flow_dragon_count_{N}d

- **公式**：过去 N 日上龙虎榜次数
- **经济含义**：游资关注度
- **实现位置**：`sentiment/dragon.py`

---

# 四、舆情类（sent_）

### sent_news_polarity_{N}d

- **公式**：过去 N 日新闻标题情感打分平均值（-1 到 1）
- **数据来源**：AKShare 新闻接口 + LLM 打分（可选 Haiku）
- **失效情境**：财经新闻常含中性表达，情感模型有偏差
- **实现位置**：`sentiment/news.py::polarity()`

### sent_research_count_{N}d

- **公式**：过去 N 日券商研报覆盖数量
- **实现位置**：`sentiment/research.py`

---

# 五、风控类（risk_）

### risk_volatility_{N}d

- **公式**：过去 N 日收益率标准差 × √252（年化）
- **常用 N**：20、60、120
- **实现位置**：`indicators/risk.py::volatility()`

### risk_amount_avg_{N}d

- **公式**：过去 N 日成交额均值
- **用途**：流动性过滤；< 5000 万通常剔除
- **实现位置**：`indicators/risk.py::avg_amount()`

### risk_drawdown_{N}d

- **公式**：过去 N 日内最大回撤
- **实现位置**：`indicators/risk.py::max_drawdown()`

---

# 六、元数据类（meta_）

### meta_market_cap_total_yi / meta_market_cap_float_yi

- **公式**：总市值 / 流通市值，单位"亿元"
- **数据要求**：用不复权价
- **实现位置**：`indicators/meta.py::market_cap()`

### meta_industry_l1 / meta_industry_l2

- **类型**：分类（申万一级/二级行业）
- **实现位置**：`indicators/meta.py::industry()`

### meta_listing_days

- **公式**：当日 - 上市日的自然日数
- **用途**：剔除新股
- **实现位置**：`indicators/meta.py::listing_days()`

---

## 因子治理流程

新增因子的标准流程：

1. **提案**：在本文档新增条目（先写文档再写代码）
2. **实现**：在指定模块按规范实现，签名 `(df: pd.DataFrame, **params) -> pd.Series`
3. **测试**：单元测试覆盖（含边界：停牌、缺失、上市初期）
4. **回填**：触发因子重算 `stock-cli factors recompute --factor {name}`
5. **验证**：在回测中观察对至少一个策略的影响
6. **登记**：在 `DATA_DICTIONARY.md` 同步更新

废弃因子：

1. 标注 `[Deprecated since YYYY-MM-DD]`
2. 至少保留两个 minor 版本
3. 期间产出告警提示使用方迁移

---

## 因子有效性评估

每个新因子在投入策略前要做基本评估（结果保存在 `data/factor_research/{factor_name}/`）：

- **覆盖率**：因子值非空的股票比例
- **分布**：均值、标准差、分位数
- **行业差异**：因子在不同行业的均值差异（避免行业偏差）
- **IC**：与未来 N 日收益的截面相关系数（信息系数）
- **IR**：IC 的均值/标准差（信息比率）
- **分组回测**：按因子分 5 组的等权回测净值差异

未做评估的因子可以入库但不允许进入生产策略。

---

## 修订历史

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-05-09 | v1.0 | 初版，登记 v1.0 计划内的全部因子 |
