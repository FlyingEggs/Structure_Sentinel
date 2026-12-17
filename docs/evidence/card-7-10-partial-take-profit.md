<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-10-partial-take-profit.md --write-evidence -->
# 证据 · card-7-10-partial-take-profit

- card: docs/task-cards/card-7-10-partial-take-profit.md
- card_sha256: 92eba252a81b7e810f9e59706b7bdd7e29b3db48d07ea41b0a27748b2fff944c
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 关闭即恒等：`partial_take_profit_r=0.0` 时 `TradeOutcome` 与卡 7-9 逐字段一致（含新字段取默认值） | `uv run pytest tests/test_backtest_calibration.py tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 分批纯函数/时序矩阵：关闭 → None；触发价 = `entry + sign×X×R`；同根止损优先不分批；只分批一次；分批后剩余仍走目标/止损 | `uv run pytest tests/test_backtest_runner.py -q --no-cov -k partial` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 收益加权：`gross_return = f×r_partial + (1−f)×r_rest`、`net_return` 扣一次全额成本 | `uv run pytest tests/test_backtest_runner.py -q --no-cov -k partial` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 契约只加两字段（`TradeOutcome` 末尾是 `partial_fraction`/`partial_price`） | `uv run python -c "from dataclasses import fields; from structure_sentinel.models.contracts import TradeOutcome; names=[f.name for f in fields(TradeOutcome)]; assert names[-2:]==['partial_fraction','partial_price'], names"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | `execution/` 零改动 | `git diff --quiet -- src/structure_sentinel/execution/` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 阈值默认值快照 + `DEFAULT_GRID` 冻结同步；JSONL round-trip 含新字段 | `uv run pytest tests/test_backtest_calibration.py tests/test_backtest_export.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 9 | 不新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 10 | 6 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `partial_take_profit_r` / `partial_fraction`） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-10-btc-1h-partial.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','partial_take_profit_r','partial_fraction')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 关闭即恒等：`partial_take_profit_r=0.0` 时 `TradeOutcome` 与卡 7-9 逐字段一致（含新字段取默认值）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 分批纯函数/时序矩阵：关闭 → None；触发价 = `entry + sign×X×R`；同根止损优先不分批；只分批一次；分批后剩余仍走目标/止损
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 收益加权：`gross_return = f×r_partial + (1−f)×r_rest`、`net_return` 扣一次全额成本
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 契约只加两字段（`TradeOutcome` 末尾是 `partial_fraction`/`partial_price`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. `execution/` 零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 阈值默认值快照 + `DEFAULT_GRID` 冻结同步；JSONL round-trip 含新字段
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 9. 不新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. 6 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `partial_take_profit_r` / `partial_fraction`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
