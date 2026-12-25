<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-56-metal-five-layers.md --write-evidence -->
# 证据 · card-9-56-metal-five-layers

- card: docs/task-cards/card-9-56-metal-five-layers.md
- card_sha256: 682b32857c535065a9ca867aafbb6d8d6a260485ea1b5e839e81317e1362b2d7
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 金属 `EngineInput` 带 bars/macro/events/fragility | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k "bars_and_fragility or macro_comes_from_fred or events_fall_back_to_opex"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 缺 FRED key 时 macro=None、events 只剩 OPEX（降级不报错） | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k "without_fred_key"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 日线取不到 → bars=() + warning（不阻断判定） | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k "bars_unavailable"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | Yahoo 多根日线（截断 + 坏包装报错） | `uv run pytest tests/test_sources_yahoo.py -q --no-cov -k "bars"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 引擎 / 阈值 / 闸门 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 54225b60b44313e5 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | c62235a5fec62fe0 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 金属 `EngineInput` 带 bars/macro/events/fragility
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 缺 FRED key 时 macro=None、events 只剩 OPEX（降级不报错）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 日线取不到 → bars=() + warning（不阻断判定）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. Yahoo 多根日线（截断 + 坏包装报错）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 引擎 / 阈值 / 闸门 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 54225b60b44313e56b77f1195243ed43ec3a152810bd20cee2ed8382bbfd470b
- 586 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: c62235a5fec62fe07cefa899a2e6a0948d0dc584fc88aebb6f4afbcc1034ec59
- Success: no issues found in 318 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
