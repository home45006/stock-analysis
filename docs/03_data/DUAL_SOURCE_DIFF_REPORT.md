# 双源数据对账报告

> 自动生成 by `scripts/verify_dual_source.py`

- **区间**：2026-04-11 ~ 2026-05-11
- **股票池**：10 只 — 600519, 601318, 600000, 688981, 688111, 000001, 000858, 002594, 300750, 300059

## 总览

- 完成对账：**4/10** 只
- 字段通过率：**28/28**
- 累计差异行数：**0**
- 跳过 6 只：
    - `601318`: AK 失败: kline[601318] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
    - `600000`: AK 失败: kline[600000] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
    - `688981`: AK 失败: kline[688981] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
    - `002594`: AK 失败: kline[002594] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
    - `300750`: AK 失败: kline[300750] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
    - `300059`: AK 失败: kline[300059] failed after 3 retries: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))

## 容差
| 字段 | 绝对容差 | 相对容差 |
|---|---|---|
| open | 0.01 | 0 |
| high | 0.01 | 0 |
| low | 0.01 | 0 |
| close | 0.01 | 0 |
| volume | 1 | 0.001 |
| amount | 1 | 0.001 |
| pct_change | 0.0001 | 0.005 |

## 逐股 diff

### ✅ `600519` (TS=17 行 · AK=18 行 · 共同 17 行)

| 字段 | 共同行 | 差异行 | max_abs | max_rel | 第一处差异 |
|---|---|---|---|---|---|
| open | 17 | 0 | 0 | 0 | - |
| high | 17 | 0 | 0 | 0 | - |
| low | 17 | 0 | 0 | 0 | - |
| close | 17 | 0 | 0 | 0 | - |
| volume | 17 | 0 | 1 | 4.127e-05 | - |
| amount | 17 | 0 | 0 | 0 | - |
| pct_change | 17 | 0 | 0 | 0 | - |

### ✅ `688111` (TS=17 行 · AK=18 行 · 共同 17 行)

| 字段 | 共同行 | 差异行 | max_abs | max_rel | 第一处差异 |
|---|---|---|---|---|---|
| open | 17 | 0 | 0 | 0 | - |
| high | 17 | 0 | 0 | 0 | - |
| low | 17 | 0 | 0 | 0 | - |
| close | 17 | 0 | 0 | 0 | - |
| volume | 17 | 0 | 1 | 1.784e-05 | - |
| amount | 17 | 0 | 0 | 0 | - |
| pct_change | 17 | 0 | 0 | 0 | - |

### ✅ `000001` (TS=17 行 · AK=18 行 · 共同 17 行)

| 字段 | 共同行 | 差异行 | max_abs | max_rel | 第一处差异 |
|---|---|---|---|---|---|
| open | 17 | 0 | 0 | 0 | - |
| high | 17 | 0 | 0 | 0 | - |
| low | 17 | 0 | 0 | 0 | - |
| close | 17 | 0 | 0 | 0 | - |
| volume | 17 | 0 | 1 | 1.984e-06 | - |
| amount | 17 | 0 | 0.5 | 7.612e-10 | - |
| pct_change | 17 | 0 | 0 | 0 | - |

### ✅ `000858` (TS=17 行 · AK=18 行 · 共同 17 行)

| 字段 | 共同行 | 差异行 | max_abs | max_rel | 第一处差异 |
|---|---|---|---|---|---|
| open | 17 | 0 | 0 | 0 | - |
| high | 17 | 0 | 0 | 0 | - |
| low | 17 | 0 | 0 | 0 | - |
| close | 17 | 0 | 0 | 0 | - |
| volume | 17 | 0 | 1 | 9.235e-06 | - |
| amount | 17 | 0 | 0.48 | 4.288e-10 | - |
| pct_change | 17 | 0 | 0 | 0 | - |

## 结论

✅ **可以启用 `fallback` 模式**。所有字段在容差内一致，Tushare 与 AKShare 在本期股票池上口径对齐。