<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-6-fuel-type-contract.md --write-evidence -->
# 证据 · card-8-6-fuel-type-contract

- card: docs/task-cards/card-8-6-fuel-type-contract.md
- card_sha256: a65b71b60a9d394cb465cc857d5b933766e45ec975e97fb514a2ebb46e6d9b1c
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 契约字段与默认值（`FuelType` 五态、`LiquidationZone.fuel_type` 默认 `UNKNOWN`、`FundamentalAnchor` 全 `None`、`EngineInput.fundamental_anchor` 默认 `None`、`FragilityInput.spiral_trigger` 默认 `None`） | `uv run pytest tests/test_fuel_type_contract.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | L3 形态汇总：同形态 → 该形态、混合 → `UNKNOWN`、空 → `UNKNOWN`，且既有用例全过 | `uv run pytest tests/test_fuel_structure.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 快照 I/O：`fuel_type` 缺省/越界/往返一致 | `uv run pytest tests/test_snapshot_io.py tests/test_snapshot_io_rejects.py tests/test_dump_snapshot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 零行为证明：三个新字段填满后 `TradePlan` 与基线逐字段相等；L3.6 结果不变 | `uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 架构定向扫描：燃料模块无 `asset_class`/品种名分支 | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 完成时 engine/execution/thresholds/pyproject/uv.lock 零改动（8-7 起 engine/thresholds/pyproject 被后续卡修改，见 §7.6；此处对不可变产物 `uv.lock` 做可复现断言） | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 注册表未扩容（仍 18 个） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 0b9ddf54676923a0 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | c981efc4aa1b5af5 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 契约字段与默认值（`FuelType` 五态、`LiquidationZone.fuel_type` 默认 `UNKNOWN`、`FundamentalAnchor` 全 `None`、`EngineInput.fundamental_anchor` 默认 `None`、`FragilityInput.spiral_trigger` 默认 `None`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. L3 形态汇总：同形态 → 该形态、混合 → `UNKNOWN`、空 → `UNKNOWN`，且既有用例全过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 快照 I/O：`fuel_type` 缺省/越界/往返一致
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 零行为证明：三个新字段填满后 `TradePlan` 与基线逐字段相等；L3.6 结果不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 架构定向扫描：燃料模块无 `asset_class`/品种名分支
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 完成时 engine/execution/thresholds/pyproject/uv.lock 零改动（8-7 起 engine/thresholds/pyproject 被后续卡修改，见 §7.6；此处对不可变产物 `uv.lock` 做可复现断言）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 注册表未扩容（仍 18 个）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 0b9ddf54676923a03b7025e544dca758950bc174c0a2851de010d54bcd6e6402
- 300 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: c981efc4aa1b5af52c50cd05fb68c73524660634769d5d5c34ae4bc1f167cd8d
- Success: no issues found in 195 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
