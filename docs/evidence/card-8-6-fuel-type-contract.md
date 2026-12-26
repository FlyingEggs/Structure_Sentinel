<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-6-fuel-type-contract.md --write-evidence -->
# 证据 · card-8-6-fuel-type-contract

- card: docs/task-cards/card-8-6-fuel-type-contract.md
- card_sha256: 46e6915384adeb77594e24b978921dc474d1395b11656bdb7bffb36c3d445fe1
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
| 7 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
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

### 7. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
