<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-66-commodity-inventory-evidence.md --write-evidence -->
# 证据 · card-9-66-commodity-inventory-evidence

- card: docs/task-cards/card-9-66-commodity-inventory-evidence.md
- card_sha256: d0cb8d5925c25c074343c1a7beab09d82eeee21bcd51baff402ec798416def26
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `inventory` 进 9-17 行 JSON 与 packet（有数据 → 值；无数据 → `null`） | `uv run pytest tests/test_services_watchlist_report.py tests/test_services_market_packet.py -q --no-cov -k "inventory"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 取数失败 / 未配码 / 空报表 → `None` + warning（不造 0） | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k "inventory"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 程序判定零改动 | `uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 引擎 / 执行 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 9231e7c9d720d23e |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9fc15e08f9a57a16 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `inventory` 进 9-17 行 JSON 与 packet（有数据 → 值；无数据 → `null`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 取数失败 / 未配码 / 空报表 → `None` + warning（不造 0）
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
- sha256: 9231e7c9d720d23e95e7075cb975509e6404abc04550f6a5237665d57ac051b0
- 608 files already formatted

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
