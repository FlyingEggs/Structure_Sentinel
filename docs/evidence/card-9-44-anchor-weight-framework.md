<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-44-anchor-weight-framework.md --write-evidence -->
# 证据 · card-9-44-anchor-weight-framework

- card: docs/task-cards/card-9-44-anchor-weight-framework.md
- card_sha256: 03b6fe220f860c76b169d3032257c3de51df6ba642218f42e115b88c6efa6937
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `anchor_weight_table.json` 四个品类齐全、每层秩唯一且 ∈{1,2,3} | `uv run pytest tests/test_services_anchor_table.py -q --no-cov -k rank_values` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 表里**没有品种名**、只有品类标识 | `uv run pytest tests/test_services_anchor_table.py -q --no-cov -k no_instrument_names` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `engine/**` 无 `asset_class ==` 分支 | `uv run python -c "import pathlib,sys; bad=[p for p in pathlib.Path('src/structure_sentinel/engine').rglob('*.py') if 'asset_class ==' in p.read_text(encoding='utf-8')]; sys.exit(0 if not bad else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 三处修正：币圈含 `cme_share` 且 `basis_carry_retention` 标 `decayed`；黄金 L0= `term_premium`、`cb_gold_buying` 在 L3.5 | `uv run pytest tests/test_services_anchor_table.py -q --no-cov -k three_corrections` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 校准规则阈值均为可观测观测量（无主观量） | `uv run pytest tests/test_services_anchor_calibration.py -q --no-cov -k observable_thresholds` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 缺品类/缺层显式报错（不猜默认） | `uv run pytest tests/test_services_anchor_table.py -q --no-cov -k missing_class_raises` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 依赖零改动 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 引擎 / 证据折扣表 / 闸门零改动（B 段落地前此条保持） | `git diff --quiet -- src/structure_sentinel/services/evidence.py src/structure_sentinel/execution/risk_gate.py` | 0 | pass | e3b0c44298fc1c14 |
| 9 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 10 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | bc0daa28c582a9a2 |
| 11 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0802f772f5c63f0d |
| 12 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 13 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `anchor_weight_table.json` 四个品类齐全、每层秩唯一且 ∈{1,2,3}
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 表里**没有品种名**、只有品类标识
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `engine/**` 无 `asset_class ==` 分支
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 三处修正：币圈含 `cme_share` 且 `basis_carry_retention` 标 `decayed`；黄金 L0= `term_premium`、`cb_gold_buying` 在 L3.5
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 校准规则阈值均为可观测观测量（无主观量）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 缺品类/缺层显式报错（不猜默认）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 引擎 / 证据折扣表 / 闸门零改动（B 段落地前此条保持）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 10. 格式检查通过
- exit: 0
- sha256: bc0daa28c582a9a24f1f8e63b2dce7d4a550830f2e90936b78db66bdeb9ac325
- 536 files already formatted

### 11. 类型检查通过
- exit: 0
- sha256: 0802f772f5c63f0d0452077e8afad6a0eeecc04ec9907068e7fa773beaaf2792
- Success: no issues found in 301 source files

### 12. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 13. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
