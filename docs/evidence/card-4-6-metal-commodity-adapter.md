<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-4-6-metal-commodity-adapter.md --write-evidence -->
# 证据 · card-4-6-metal-commodity-adapter

- card: docs/task-cards/card-4-6-metal-commodity-adapter.md
- card_sha256: 1390fb3d3a7911e169f7ac0c164e70d9f2c1d9d5f444affafb156897a4b15aff
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 三个新模块的测试通过 | `uv run pytest tests/test_adapters_metal.py tests/test_adapters_commodity.py tests/test_session_rules.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 2 | 全量测试通过（覆盖率 ≥ 96%） | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 3 | 类型检查通过 | `uv run mypy .` | 0 | pass | d8054f4c5c30e00c |
| 4 | 分层契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 5 | 引擎零改动（以证据生成时刻为准） | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 三个新模块的测试通过
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 全量测试通过（覆盖率 ≥ 96%）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 类型检查通过
- exit: 0
- sha256: d8054f4c5c30e00c4a5f04c3cdac6608beeaa297f260ea25c1c248aceacad089
- Success: no issues found in 138 source files

### 4. 分层契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 5. 引擎零改动（以证据生成时刻为准）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
