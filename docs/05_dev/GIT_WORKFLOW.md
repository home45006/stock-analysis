# Git 工作流

> 单人项目同样需要 Git 规范。它是你的"撤销键"和"时间机器"。

---

## 分支策略

简化版 Git Flow，三类分支：

| 分支 | 用途 | 生命周期 |
|---|---|---|
| `main` | 稳定可用版本，每个 commit 都能跑 | 永久 |
| `dev` | 集成开发分支 | 永久 |
| `feature/*` | 功能开发 | 短期，合并后删除 |
| `fix/*` | Bug 修复 | 短期，合并后删除 |
| `experiment/*` | 实验性策略/参数尝试 | 不强制合并 |

**规则**：

- `main` 只接收来自 `dev` 的合并，且必须打 tag
- `dev` 接收 `feature/*` 与 `fix/*` 的合并
- 单人项目可以直接 `dev` 上开发，但**任何破坏性改动**必须开 `feature` 分支
- `experiment/*` 用完不合并，作为"调研日志"保留

---

## Commit 消息规范

使用 **Conventional Commits**：

```
<type>(<scope>): <subject>

[optional body]

[optional footer]
```

**type**：

| 类型 | 说明 |
|---|---|
| `feat` | 新功能 |
| `fix` | Bug 修复 |
| `docs` | 文档变更 |
| `style` | 格式调整（不影响逻辑） |
| `refactor` | 重构（无功能变更） |
| `perf` | 性能优化 |
| `test` | 测试相关 |
| `chore` | 构建、依赖、配置 |
| `revert` | 回滚 |

**scope**：模块名，如 `data`, `strategy`, `backtest`, `dashboard`。

**示例**：

```
feat(strategy): 新增 MACD 动量策略

- 实现 macd_momentum 策略类
- 配置文件 config/strategies/macd_momentum.yaml
- 单元测试覆盖正/负/边界用例

Refs: #STRATEGY-002
```

```
fix(data): 修正前复权价格在除权日的跳变

AKShare 返回的前复权数据在除权日存在 1 日延迟，导致
当日 close 与 next_open 之间有非交易性跳空。修复办法
是在 fetcher 拉取后做后处理对齐。

Fixes: #BUG-013
```

**reject 模式**：

- ❌ `update`、`fix bug`、`改了一些代码`
- ❌ 一次 commit 改 10 个文件涉及 3 个无关功能
- ✅ 一次 commit 表达一个清晰的意图，5–20 行代码变更为佳

---

## Tag 与版本

遵循 **SemVer**：`v{major}.{minor}.{patch}`

| 升级 | 触发场景 |
|---|---|
| `patch` | Bug 修复、文档变更 |
| `minor` | 新策略、新因子、新 Dashboard 页面 |
| `major` | API 契约变更（loader/strategy/backtest 接口）、数据 schema 不兼容变更 |

每次合并到 `main` 后打 tag：

```bash
git tag -a v0.1.0 -m "数据底座 + AKShare 抓取 + DuckDB 存储"
git push origin v0.1.0
```

每个 tag 必须更新 `CHANGELOG.md`。

---

## 工作流示例

### 开发新策略

```bash
git checkout dev
git pull
git checkout -b feature/strategy-macd-momentum

# 开发...
git add src/strategies/macd_momentum.py tests/strategies/test_macd_momentum.py
git commit -m "feat(strategy): 新增 MACD 动量策略"

# 同步开发期间的 dev 变更
git fetch
git rebase origin/dev

# 完成后
git push -u origin feature/strategy-macd-momentum
# 在 GitHub/GitLab 上发起 PR 到 dev（或本地 merge）
```

### 紧急修复

```bash
git checkout main
git checkout -b fix/akshare-empty-response

# 修复...
git commit -m "fix(data): 处理 akshare 偶发返回空 DataFrame 的情况"

# 合并回 main 与 dev
git checkout main && git merge --no-ff fix/akshare-empty-response
git tag -a v0.1.1 -m "修复 akshare 空响应"
git checkout dev && git merge --no-ff fix/akshare-empty-response
```

---

## .gitignore 必备

```gitignore
# 数据（绝对不要提交，可能很大且包含敏感信息）
data/
*.parquet
*.duckdb
*.db

# 日志
logs/
*.log

# 凭证（绝对不要提交）
.env
config/secrets.yaml
*.key
*.pem

# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/

# IDE
.vscode/
.idea/
*.swp

# OS
.DS_Store
Thumbs.db
```

---

## 大文件处理

数据文件**绝不进 git**。如果实在需要分享：

- 小文件（< 10 MB）的测试 fixture 可以入库
- 中等文件用 git LFS（需要先 `git lfs install`）
- 大数据集放云存储（OSS / S3），仓库中只放下载脚本

---

## 提交前检查（pre-commit）

`.pre-commit-config.yaml`：

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.4.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        files: ^src/
  - repo: local
    hooks:
      - id: pytest-unit
        name: pytest unit
        entry: pytest tests/unit -q
        language: system
        pass_filenames: false
```

安装：`pre-commit install`

---

## 回滚策略

| 场景 | 命令 |
|---|---|
| 撤销最近一次 commit（保留改动）| `git reset --soft HEAD~1` |
| 撤销最近一次 commit（丢弃改动）| `git reset --hard HEAD~1` |
| 撤销已 push 的 commit（生成反向 commit）| `git revert <sha>` |
| 临时保存当前改动 | `git stash` / `git stash pop` |

**绝对禁止**对已合入 `main` 的提交做 `force push`。

---

## 数据 / 策略实验的分支建议

- 调参实验在 `experiment/strategy-trend-ma-tune-2026-05` 分支跑，结果保存在 `data/backtest/runs/{run_id}/`
- 分支可以不合并，作为日志保留
- 重要发现写到 `docs/09_process/INVESTMENT_JOURNAL_*.md`
