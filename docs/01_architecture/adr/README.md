# 架构决策记录（ADR）

每一条记录一个不可轻易回退的技术决策，使用 4 段式：背景、选项、决定、后果。

| 编号 | 决策 | 状态 | 日期 |
|---|---|---|---|
| [0001](0001-storage-duckdb.md) | 选用 DuckDB + Parquet 作为存储层 | Accepted | 2026-05-09 |
| [0002](0002-backtest-vectorbt.md) | 回测主框架选 vectorbt | Accepted | 2026-05-09 |
| [0003](0003-data-source-akshare.md) | 数据源以 AKShare 为主、Tushare 为备 | Accepted | 2026-05-09 |
| [0004](0004-factor-wide-table.md) | 因子统一沉淀为每日截面宽表 | Accepted | 2026-05-09 |
| [0005](0005-single-machine-deploy.md) | 采用单机单用户部署，不引入容器编排 | Accepted | 2026-05-09 |

**新增 ADR 流程**：编号顺延 → 复制 ADR 模板 → 填写四段 → 在本表登记 → PR 评审。已 Accepted 的 ADR 不修改，需要变更时新写一条标注"Supersedes #XXXX"。
