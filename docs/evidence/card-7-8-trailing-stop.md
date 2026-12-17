<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-8-trailing-stop.md --write-evidence -->
# 证据 · card-7-8-trailing-stop

- card: docs/task-cards/card-7-8-trailing-stop.md
- card_sha256: 01a98b9e6f3140d503ca4ae148b73f35d89189e521af05fcc37b68bd5c753050
- tool_version: 1
- result: fail

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 两个新阈值的默认值是 **0.0 / 1.0**，且 `trail_trigger_r = 0` 时 runner 行为与现状逐字段一致 | `uv run pytest tests/test_backtest_calibration.py tests/test_backtest_runner.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `next_trailing_stop`：未触发不动 / 触发后只收紧不放松 / 多空对称 / 无止损或 R≤0 返回 None | `uv run pytest tests/test_engine_exit.py -q --no-cov -k trail` | 0 | pass | 9ee9203ef08eee18 |
| 3 | runner：用**上一根已收盘 bar** 极值更新止损（同根不自证）、止损优先、`TradeOutcome.stop_loss` 记移动后的止损 | `uv run pytest tests/test_backtest_runner.py -q --no-cov -k trail` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 阈值快照与验收门槛冻结测试同步通过 | `uv run pytest tests/test_backtest_calibration.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 7 | 引擎零品种名 | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 契约 / 执行层零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/` | 1 | fail | e3b0c44298fc1c14 |
| 9 | 不新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 10 | trail 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `trail_trigger_r`） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-8-btc-1h-trail.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','trail_trigger_r')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 成本敏感性 4 组报表已归档（各含 `spread_bps` / `commission_bps` / `verdict`） | `uv run python -c "import pathlib,sys; names=('card-7-8-cost-0-0.md','card-7-8-cost-2-0.md','card-7-8-cost-2-4.md','card-7-8-cost-5-10.md'); d=pathlib.Path('docs/reports'); ok=all(all(k in (d/n).read_text(encoding='utf-8') for k in ('spread_bps','commission_bps','verdict')) for n in names if (d/n).exists()); sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 两个新阈值的默认值是 **0.0 / 1.0**，且 `trail_trigger_r = 0` 时 runner 行为与现状逐字段一致
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `next_trailing_stop`：未触发不动 / 触发后只收紧不放松 / 多空对称 / 无止损或 R≤0 返回 None
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. runner：用**上一根已收盘 bar** 极值更新止损（同根不自证）、止损优先、`TradeOutcome.stop_loss` 记移动后的止损
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 阈值快照与验收门槛冻结测试同步通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 7. 引擎零品种名
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 契约 / 执行层零改动
- exit: 1
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 不新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. trail 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `trail_trigger_r`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 成本敏感性 4 组报表已归档（各含 `spread_bps` / `commission_bps` / `verdict`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
