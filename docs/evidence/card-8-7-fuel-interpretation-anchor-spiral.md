<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-7-fuel-interpretation-anchor-spiral.md --write-evidence -->
# 证据 · card-8-7-fuel-interpretation-anchor-spiral

- card: docs/task-cards/card-8-7-fuel-interpretation-anchor-spiral.md
- card_sha256: dcd0060e21f14d584369dd961620fe3227a00aff489d0b3eba6ee9453be602a4
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `gamma_regime` 与 `evaluate_anchor` 规则矩阵（边界/冲突/缺项/方向不合法） | `uv run pytest tests/test_anchor.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | L3 形态分支：`GAMMA_HEDGE+NEGATIVE → resistance_inverted=True`；非 GEX/默认 `UNKNOWN` 均 `False` | `uv run pytest tests/test_fuel_structure.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | L5 上方乘数：默认阈值中性；`POSITIVE/0.5` 把 `up_side_heavy` 压回；`NEGATIVE/2.0` 放大；非 GEX 忽略 | `uv run pytest tests/test_odds.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | L3.6 螺旋：默认 1.0 不改数、覆盖后按比例缩仓、只降仓且无否决词 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 流水线：`CONFLICT` 抬门槛（默认 1.0 不变）/降仓、`layer_3_5_anchor` + `\|SPIRAL` 标签、锚为 `None` 时与 8-6 一致 | `uv run pytest tests/test_engine_pipeline.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 阈值默认快照与新键覆盖 | `uv run pytest tests/test_thresholds.py tests/test_backtest_calibration.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 架构：燃料/锚定模块无 `asset_class`/品种分支、且不做否决 | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 分层契约覆盖 `services.anchor` | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 依赖未动 + 契约已扩（口径回填：9-54 已加 websockets，断言改「httpx 仍在 + websockets 已入」） | `uv run python -c "import pathlib; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); assert 'httpx>=0.27' in t and 'websockets>=16.1.1' in t and 'structure_sentinel.services.anchor' in t"` | 0 | pass | e3b0c44298fc1c14 |
| 10 | `uv.lock` 零改动 | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 12 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 13 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 14 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 15 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `gamma_regime` 与 `evaluate_anchor` 规则矩阵（边界/冲突/缺项/方向不合法）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. L3 形态分支：`GAMMA_HEDGE+NEGATIVE → resistance_inverted=True`；非 GEX/默认 `UNKNOWN` 均 `False`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. L5 上方乘数：默认阈值中性；`POSITIVE/0.5` 把 `up_side_heavy` 压回；`NEGATIVE/2.0` 放大；非 GEX 忽略
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. L3.6 螺旋：默认 1.0 不改数、覆盖后按比例缩仓、只降仓且无否决词
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 流水线：`CONFLICT` 抬门槛（默认 1.0 不变）/降仓、`layer_3_5_anchor` + `|SPIRAL` 标签、锚为 `None` 时与 8-6 一致
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 阈值默认快照与新键覆盖
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 架构：燃料/锚定模块无 `asset_class`/品种分支、且不做否决
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 分层契约覆盖 `services.anchor`
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 9. 依赖未动 + 契约已扩（口径回填：9-54 已加 websockets，断言改「httpx 仍在 + websockets 已入」）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. `uv.lock` 零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 12. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 13. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 14. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 15. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
