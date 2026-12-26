<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-65-commodity-term-structure-live.md --write-evidence -->
# 证据 · card-9-65-commodity-term-structure-live

- card: docs/task-cards/card-9-65-commodity-term-structure-live.md
- card_sha256: d0a5b60634617f5914e9182a81462516fdf24de58369f35d5851fd457970bf43
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `term_signal` 接入：有全合约 → `roll_yield` / `term_structure` 有值；缺月 → None；取数失败 → None + warning | `uv run pytest tests/test_adapters_commodity.py -q --no-cov -k "term_structure or roll_yield"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 符号口径沿用 9-24（`BACKWARDATION` 为正值） | `uv run pytest tests/test_roll_yield.py tests/test_adapters_commodity.py -q --no-cov -k "backwardation or contango or sign"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 程序判定零改动 | `uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 引擎 / 执行 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 153b5abe66b22354 |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9fc15e08f9a57a16 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `term_signal` 接入：有全合约 → `roll_yield` / `term_structure` 有值；缺月 → None；取数失败 → None + warning
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 符号口径沿用 9-24（`BACKWARDATION` 为正值）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 程序判定零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 引擎 / 执行 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: 153b5abe66b2235486f1e2a71eb64184baedc32e2a703cec4f6a5e3dc5f7b441
- 607 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 9fc15e08f9a57a1637ef0077812fc29cd5dd13287594801fc1e547b8dc44dccd
- Success: no issues found in 322 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
